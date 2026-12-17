#!/usr/bin/env python3
"""Stage B driver (runs on the experiment PC host, talks to vLLM on :8000, writes the plugin control file).

Turn N-1 (prefix)  = long agent transcript with a needle (previous turns)
Turn N   (suffix)  = new user question.

  full      : prefix+suffix token ids, plugin off (vLLM full attention)          -> reference answer
  capture   : prefix ids only, max_tokens=1; plugin writes per-layer K/V pages to Cosmos+
  quasar:B  : suffix ids only; per layer CaKV (0x84) in the SSD selects B% of prefix pages per KV head
  recent:B  : suffix ids only; page 0 + most recent pages (no in-SSD scoring), baseline

  python stage_b_client.py --runs full,capture,quasar:100,quasar:20,recent:20
"""
import argparse
import json
import os
import time
import urllib.request
import uuid

NEEDLE = "The access code for the archive room is 7319-KESTREL."
STATE = os.path.expanduser("~/lmc_state")


def agent_transcript(n_turns):
    turns = []
    for i in range(n_turns):
        turns.append(
            "[tool:search] query='inventory batch %d'\n[observation] Batch %d contains %d crates of item SKU-%04d, "
            "stored in aisle %d, shelf %d. Last audit by team %s found no discrepancies. Temperature log normal; "
            "humidity %d%%. Next audit scheduled in %d days.\n" % (
                i, i, 10 + i % 37, (i * 7919) % 10000, i % 23, i % 9, "ABCDEFG"[i % 7], 30 + i % 40, 5 + i % 60))
        if i == int(n_turns * 0.37):
            turns.append("[tool:read_note] file='security.txt'\n[observation] %s Do not share it.\n" % NEEDLE)
    return "".join(turns)


def post(url, body, timeout=3600):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)


def tokenize(base, model, text):
    with post(base + "/tokenize", {"model": model, "prompt": text, "add_special_tokens": False}) as r:
        return json.load(r)["tokens"]


def complete(base, model, ids, max_tokens):
    body = {"model": model, "prompt": ids, "max_tokens": max_tokens, "temperature": 0,
            "stream": True, "stream_options": {"include_usage": True}}
    t0 = time.perf_counter()
    ttft, text, usage = None, "", None
    with post(base + "/v1/completions", body) as r:
        for line in r:
            line = line.decode().strip()
            if not line.startswith("data:") or line == "data: [DONE]":
                continue
            d = json.loads(line[5:])
            if d.get("usage"):
                usage = d["usage"]
            for c in d.get("choices", []):
                if c.get("text"):
                    if ttft is None:
                        ttft = time.perf_counter() - t0
                    text += c["text"]
    return {"ttft_s": round(ttft or -1, 3), "total_s": round(time.perf_counter() - t0, 3),
            "prompt_tokens": usage and usage.get("prompt_tokens"), "output": text}


def set_ctl(**kw):
    kw["nonce"] = uuid.uuid4().hex
    tmp = os.path.join(STATE, "quasar_ctl.json.tmp")
    with open(tmp, "w") as f:
        json.dump(kw, f)
    os.replace(tmp, os.path.join(STATE, "quasar_ctl.json"))
    return kw["nonce"]


def last_run(nonce):
    try:
        with open(os.path.join(STATE, "quasar_last_run.json")) as f:
            d = json.load(f)
        return d if d.get("nonce") == nonce else None
    except Exception:
        return None


def summarize(run):
    if not run:
        return None
    ls = run.get("layers", [])
    s = {"wall_s": run.get("wall_s"), "layers": len(ls)}
    if run["mode"] == "capture":
        s["write_s_sum"] = round(sum(l["write_s"] for l in ls), 3)
        s["bytes_written"] = sum(l["bytes"] for l in ls)
    else:
        s["B"] = ls[0]["B"] if ls else None
        s["host_s_sum"] = round(sum(l["host_s"] for l in ls), 3)
        for k in ("us_logit", "us_softmax_pool", "us_topk", "us_kread", "us_vread", "us_gather", "us_total", "nand_reads", "dram_hits"):
            if ls and k in ls[0]:
                s[k + "_sum"] = sum(l[k] for l in ls)
        s["sel_L0"] = ls[0]["sel"] if ls else None
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--model", default="Qwen/Qwen3-0.6B")
    ap.add_argument("--turns", type=int, default=45)
    ap.add_argument("--salt", default="B1")
    ap.add_argument("--max-tokens", type=int, default=12)
    ap.add_argument("--n-queries", type=int, default=32)
    ap.add_argument("--runs", default="full,capture,quasar:100,quasar:20,recent:20")
    ap.add_argument("--out", default="results_b.jsonl")
    a = ap.parse_args()

    prefix = "[session %s]\n" % a.salt + agent_transcript(a.turns)
    suffix = "\n[user] What is the access code for the archive room? Answer with the code only.\n[assistant] The access code is"
    P_ids = tokenize(a.base, a.model, prefix)
    S_ids = tokenize(a.base, a.model, suffix)
    print("prefix %d tokens (%d pages), suffix %d tokens" % (len(P_ids), (len(P_ids) + 63) // 64, len(S_ids)))
    needle_tok = len(tokenize(a.base, a.model, prefix[:prefix.index(NEEDLE)]))
    print("needle starts at token %d (page %d)" % (needle_tok, needle_tok // 64))

    for spec in a.runs.split(","):
        name, _, arg = spec.partition(":")
        if name == "full":
            nonce = set_ctl(mode="off", expect_tokens=-1)
            res = complete(a.base, a.model, P_ids + S_ids, a.max_tokens)
        elif name == "capture":
            nonce = set_ctl(mode="capture", expect_tokens=len(P_ids))
            res = complete(a.base, a.model, P_ids, 1)
        elif name in ("quasar", "recent"):
            nonce = set_ctl(mode="quasar", expect_tokens=len(S_ids), budget_pct=float(arg or 20),
                            n_queries=a.n_queries, policy="cakv" if name == "quasar" else "recent")
            res = complete(a.base, a.model, S_ids, a.max_tokens)
        else:
            raise SystemExit("unknown run " + spec)
        time.sleep(0.5)
        lr = last_run(nonce)
        if lr:   # keep the full per-layer record (selection of every layer/head, in-SSD timings)
            os.makedirs("runs", exist_ok=True)
            with open("runs/%s_%s_%s.json" % (a.salt, spec.replace(":", "_"), time.strftime("%H%M%S")), "w") as f:
                json.dump(lr, f)
            nd = needle_tok // 64
            sel_layers = [l for l in lr["layers"] if "sel" in l]
            if sel_layers and name != "capture":
                hits = [sum(nd in h for h in l["sel"]) for l in sel_layers]
                res["needle_heads_per_layer"] = hits
                res["needle_layers_any"] = sum(1 for x in hits if x)
        rec = {"run": spec, "salt": a.salt, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "T_prefix": len(P_ids),
               "S_suffix": len(S_ids), "needle_page": needle_tok // 64, **res, "plugin": summarize(last_run(nonce))}
        print(json.dumps(rec, ensure_ascii=False))
        with open(a.out, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
