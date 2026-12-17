#!/usr/bin/env python3
"""B' driver: the stage A client prompt as a two-turn conversation, sent as plain text (baseline style).

  turn N-1  : prefix (agent transcript with a needle).  kv_transfer_params {"quasar":{"store":true}}
              -> LMCache stores its chunks (baseline) + QUASAR writes per-layer pages to Cosmos+.
  turn N    : prefix + new question, three ways:
     lmcache      : no quasar params -> baseline LMCache hit (full prefix KV loaded into vLLM)
     quasar:B     : {"quasar":{"budget_pct":B}}   -> per-layer in-SSD CaKV selection, vLLM paged kernel
     recent:B     : {"quasar":{"budget_pct":B,"policy":"recent"}} -> page 0 + most recent pages

  python bp_client.py --runs store,lmcache,quasar:100,quasar:20,recent:20,quasar:10
"""
import argparse
import json
import os
import re
import time
import urllib.request

NEEDLE_FMT = "The access code for the archive room is %s."
NEEDLE = NEEDLE_FMT % "7319-KESTREL"
STATE = os.path.expanduser("~/lmc_state")


def agent_transcript(n_turns, needle_pos=0.37, needle=None):
    needle = needle or NEEDLE
    turns = []
    for i in range(n_turns):
        turns.append(
            "[tool:search] query='inventory batch %d'\n[observation] Batch %d contains %d crates of item SKU-%04d, "
            "stored in aisle %d, shelf %d. Last audit by team %s found no discrepancies. Temperature log normal; "
            "humidity %d%%. Next audit scheduled in %d days.\n" % (
                i, i, 10 + i % 37, (i * 7919) % 10000, i % 23, i % 9, "ABCDEFG"[i % 7], 30 + i % 40, 5 + i % 60))
        if i == int(n_turns * needle_pos):
            turns.append("[tool:read_note] file='security.txt'\n[observation] %s Do not share it.\n" % needle)
    return "".join(turns)


def post(url, body, timeout=3600):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)


def ntok(base, model, text):
    with post(base + "/tokenize", {"model": model, "prompt": text, "add_special_tokens": False}) as r:
        return len(json.load(r)["tokens"])


def complete(base, model, prompt, max_tokens, ktp, ignore_eos=False):
    body = {"model": model, "prompt": prompt, "max_tokens": max_tokens, "temperature": 0,
            "stream": True, "stream_options": {"include_usage": True}}
    if ignore_eos:
        body["ignore_eos"] = True          # vLLM extra sampling param: generate exactly max_tokens
    if ktp:
        body["kv_transfer_params"] = ktp
    t0 = time.perf_counter()
    w_send = time.time()
    ttft, text, usage, w_first, w_toks, rid = None, "", None, None, [], None
    with post(base + "/v1/completions", body) as r:
        for line in r:
            line = line.decode().strip()
            if not line.startswith("data:") or line == "data: [DONE]":
                continue
            d = json.loads(line[5:])
            rid = rid or d.get("id")
            if d.get("usage"):
                usage = d["usage"]
            for c in d.get("choices", []):
                if c.get("text"):
                    if ttft is None:
                        ttft = time.perf_counter() - t0
                        w_first = time.time()
                    w_toks.append(round(time.time(), 4))
                    text += c["text"]
    # wall-clock marks (same clock as the connector timeline and the LMCache server log)
    return {"ttft_s": round(ttft or -1, 3), "total_s": round(time.perf_counter() - t0, 3),
            "prompt_tokens": usage and usage.get("prompt_tokens"),
            "completion_tokens": usage and usage.get("completion_tokens"), "output": text,
            "w_send": round(w_send, 4), "w_first": w_first and round(w_first, 4), "w_done": round(time.time(), 4),
            "w_toks": w_toks, "id": rid}


def last_route(after):
    """Routing decisions (route="auto" requests) the connector logged since `after`."""
    try:
        with open(os.path.join(STATE, "quasar_route.jsonl")) as f:
            recs = [json.loads(x) for x in f if x.strip()]
        return [r for r in recs if r.get("t", 0) >= after]
    except Exception:
        return []


def last_run(after):
    try:
        with open(os.path.join(STATE, "quasar_bp_last.json")) as f:
            d = json.load(f)
        return d if d.get("t0", 0) >= after else None
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--model", default="Qwen/Qwen3-0.6B")
    ap.add_argument("--turns", type=int, default=45)
    ap.add_argument("--salt", default="BP1")
    ap.add_argument("--max-tokens", type=int, default=12)
    ap.add_argument("--n-queries", type=int, default=32)
    ap.add_argument("--runs", default="store,lmcache,quasar:100,quasar:20,recent:20,quasar:10")
    ap.add_argument("--out", default="results_bp.jsonl")
    ap.add_argument("--needle-pos", type=float, default=0.37, help="needle turn as a fraction of --turns")
    ap.add_argument("--code", default="7319-KESTREL", help="the secret the question asks for")
    ap.add_argument("--ignore-eos", action="store_true", help="generate exactly --max-tokens tokens")
    ap.add_argument("--batch-q", type=int, default=None,
                    help="instead of the needle, ask how many crates batch N holds (answer 10 + N %% 37)")
    a = ap.parse_args()

    needle = NEEDLE_FMT % a.code
    prefix = "[session %s]\n" % a.salt + agent_transcript(a.turns, a.needle_pos, needle)
    suffix = "\n[user] What is the access code for the archive room? Answer with the code only.\n[assistant] The access code is"
    if a.batch_q is not None:
        # a plain fact from one tool observation (not the needle); the prefix is unchanged, so one store serves all
        suffix = ("\n[user] How many crates does batch %d contain? Answer with the number only.\n"
                  "[assistant] Batch %d contains" % (a.batch_q, a.batch_q))
        a.code = str(10 + a.batch_q % 37)
    target = needle if a.batch_q is None else "Batch %d contains" % a.batch_q   # text the answer is in
    T_tok = ntok(a.base, a.model, prefix)
    needle_tok = ntok(a.base, a.model, prefix[:prefix.index(target)])

    def is_correct(out):
        if a.batch_q is None:
            return a.code in out
        m = re.match(r"\s*(\d+)", out)       # the first number of the continuation "Batch N contains"
        return bool(m) and m.group(1) == a.code
    print("prefix %d tok, needle at token %d (page %d)" % (T_tok, needle_tok, needle_tok // 64))
    os.makedirs("runs_bp", exist_ok=True)
    for spec in a.runs.split(","):
        name, _, arg = spec.partition(":")
        t_start = time.time()
        if name == "store":
            res = complete(a.base, a.model, prefix, 1, {"quasar": {"store": True}})
        elif name == "lmcache":
            res = complete(a.base, a.model, prefix + suffix, a.max_tokens, None, a.ignore_eos)
        elif name in ("quasar", "recent"):
            res = complete(a.base, a.model, prefix + suffix, a.max_tokens,
                           {"quasar": {"budget_pct": float(arg or 20), "n_queries": a.n_queries,
                                       "policy": "cakv" if name == "quasar" else "recent"}}, a.ignore_eos)
        elif name == "auto":
            # tier-aware routing: L1 hit -> LMCache path, prefix only on the SSD -> QUASAR (budget arg, n_queries)
            res = complete(a.base, a.model, prefix + suffix, a.max_tokens,
                           {"quasar": {"route": "auto", "budget_pct": float(arg or 20), "n_queries": a.n_queries,
                                       "policy": "cakv"}}, a.ignore_eos)
        elif name == "automismatch":
            # same question, but the first prompt line differs from the stored prefix -> no QUASAR index match
            res = complete(a.base, a.model, "[session %s-other]\n" % a.salt + prefix.split("\n", 1)[1] + suffix,
                           a.max_tokens, {"quasar": {"route": "auto", "budget_pct": float(arg or 20),
                                                     "n_queries": a.n_queries}}, a.ignore_eos)
        elif name == "lmchalf":
            # plain LMCache request on the first half of the prefix (puts only those chunks into L1)
            res = complete(a.base, a.model, prefix[:len(prefix) // 2], 1, None)
        elif name == "oracle":
            # diagnostic: 5 pages chosen with knowledge of the answer position (page 0, the answer page and its
            # two neighbours, the last stored page), plain NVMe reads; isolates the effect of the page budget
            P = (T_tok - 1) // 64
            p = needle_tok // 64
            pages = sorted({0, max(0, p - 1), p, min(P - 1, p + 1), P - 1})
            res = complete(a.base, a.model, prefix + suffix, a.max_tokens,
                           {"quasar": {"budget_pct": 10, "policy": "fixed", "pages": pages}}, a.ignore_eos)
        else:
            raise SystemExit("unknown run " + spec)
        time.sleep(0.5)
        lr = last_run(t_start)
        route = last_route(t_start)
        summ = None
        if lr and name in ("auto", "automismatch") and not any(r["decision"] == "QUASAR" for r in route):
            lr = None      # an LMCache-routed request leaves the previous QUASAR run file alone
        if lr:
            with open("runs_bp/%s_%s_%s.json" % (a.salt, spec.replace(":", "_"), time.strftime("%H%M%S")), "w") as f:
                json.dump(lr, f)
            ls = lr["layers"]
            summ = {"phase": lr["phase"], "T": lr.get("T"), "P": lr.get("P"), "B": lr.get("B"), "wall_s": lr.get("wall_s")}
            if lr["phase"] == "store":
                summ["write_s_sum"] = round(sum(l["write_s"] for l in ls), 3)
                summ["bytes"] = sum(l["bytes"] for l in ls)
            else:
                summ["ssd_s_sum"] = round(sum(l["ssd_s"] for l in ls), 3)
                summ["fill_s_sum"] = round(sum(l["fill_s"] for l in ls), 3)
                for k in ("us_logit", "us_softmax_pool", "us_gather", "us_total", "nand_reads"):
                    if k in ls[0]:
                        summ[k + "_sum"] = sum(l[k] for l in ls)
                nd = needle_tok // 64
                hits = [sum(nd in h for h in l["sel"]) for l in ls]
                summ["needle_heads_per_layer"] = hits
                summ["needle_layers_any"] = sum(1 for x in hits if x)
        rec = {"run": spec, "salt": a.salt, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "prefix_tok": T_tok,
               "needle_page": needle_tok // 64, "needle_pos": a.needle_pos, "code": a.code, "n_queries": a.n_queries,
               "batch_q": a.batch_q, "max_tokens": a.max_tokens, "ignore_eos": a.ignore_eos,
               **res, "correct": None if name in ("store", "lmchalf") else is_correct(res["output"]), "quasar": summ,
               "route": [{k: r[k] for k in ("decision", "l1_hit_tok", "cover", "T")} for r in route] or None}
        print(json.dumps(rec, ensure_ascii=False))
        with open(a.out, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
