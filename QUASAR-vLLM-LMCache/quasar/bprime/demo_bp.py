#!/usr/bin/env python3
"""OpenQUASAR B' live demo (experiment PC, stack_bp.sh up with LMC_CHUNK=64, Cosmos+ board running).

Default: the thesis flow with tier-aware routing (kv_transfer_params.quasar.route = "auto").
  1. turn N-1   : store (LMCache keeps its chunks in L1 + on the SSD; QUASAR writes its K/V pages to the SSD)
  2. turn N     : route=auto -> the prefix is in host DRAM (LMCache L1) -> LMCache path, QUASAR stays out
  3. restart    : vLLM + LMCache server restart, host DRAM is empty (~90 s + a short warm-up)
  4. turn N     : route=auto -> nothing in L1, prefix on the SSD -> QUASAR: the SSD scores the prefix per layer
                  and returns only the selected pages
  5. comparison : the same question without QUASAR -> LMCache loads the whole prefix from the SSD (L2)

  ~/qenv/bin/python demo_bp.py                  # all five steps (restart included)
  ~/qenv/bin/python demo_bp.py --part 1         # steps 1-2 only, then stop (e.g. show a recording of the restart)
  ~/qenv/bin/python demo_bp.py --part 2 --salt DEMO1   # steps 4-5 on a stack restarted after --part 1
  ~/qenv/bin/python demo_bp.py --classic        # the earlier demo: LMCache / QUASAR / recent pages on one server
"""
import argparse
import math
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bp_client import NEEDLE_FMT, agent_transcript, complete, last_route, last_run, ntok  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
B_ = "\033[1m"
G_ = "\033[32m"
R_ = "\033[31m"
C_ = "\033[36m"
D_ = "\033[2m"
N_ = "\033[0m"


def line(c="-"):
    print(D_ + c * 78 + N_)


def show_answer(res, code):
    ok = code in res["output"]
    print("   answer : %s%r%s" % (G_ if ok else R_, res["output"].split("\n")[0], N_))
    print("   TTFT   : %.2f s   (%s)" % (res["ttft_s"], "correct" if ok else "WRONG"))
    return ok


def show_ssd(lr, npage):
    """Per-step in-SSD times of a QUASAR select run (summed over the 28 layers)."""
    if not (lr and lr["phase"] == "select" and "us_total" in lr["layers"][0]):
        return None
    Ls = lr["layers"]
    s = lambda k: sum(l.get(k, 0) for l in Ls) / 1e6
    kv = sum(l.get("kv_bytes", 0) for l in Ls) / 2 ** 20
    hit = sum(1 for l in Ls if any(npage in h for h in l["sel"]))
    print("   in SSD : K scan %.2f s | Q.K^T %.2f s | softmax+pool %.2f s | top-k %.3f s | V read %.2f s | gather %.2f s"
          % (s("us_kread"), s("us_logit"), s("us_softmax_pool"), s("us_topk"), s("us_vread"), s("us_gather")))
    print("   host   : %.0f MiB of selected K/V over NVMe in %.2f s; needle page chosen in %d/%d layers"
          % (kv, sum(l.get("h_kvread_s", 0) for l in Ls), hit, len(Ls)))
    return hit


def show_route(t0, P, B):
    for r in last_route(t0):
        if r["decision"] == "QUASAR":
            print(C_ + "   [route] L1 hit %d, SSD prefix %d tokens -> QUASAR (B = %d of %d pages per KV head)"
                  % (r["l1_hit_tok"], r["T"], B, P) + N_)
        elif r["decision"] == "LMCACHE_L1":
            print(C_ + "   [route] L1 hit %d/%d tokens -> LMCache" % (r["l1_hit_tok"], r["cover"]) + N_)
        else:
            print(C_ + "   [route] %s: L1 hit %d/%d tokens -> LMCache" % (r["decision"], r["l1_hit_tok"], r["cover"]) + N_)


def restart_stack(a):
    print(" [restart] vLLM + LMCache server restart (host DRAM cache emptied; SSD contents kept) ...")
    t0 = time.time()
    env = dict(os.environ, LMC_CHUNK=str(a.chunk))
    subprocess.run([os.path.join(HERE, "stack_bp.sh"), "restart"], cwd=HERE, env=env, check=True,
                   stdout=subprocess.DEVNULL)
    complete(a.base, a.model, "Hello", 1, None)          # warm-up (first request after a start is slow)
    print("            ready after %.0f s (incl. warm-up)" % (time.time() - t0))


def route_demo(a, needle, prefix, suffix, npage, T_tok):
    P = T_tok // 64
    B = max(1, min(P, int(math.ceil(P * a.budget / 100.0))))     # same rule as the connector
    auto = {"quasar": {"route": "auto", "budget_pct": a.budget, "n_queries": a.n_queries, "policy": "cakv"}}
    rows = []
    if a.part in (0, 1):
        if not a.skip_store:
            print(B_ + " [1] turn N-1: store" + N_)
            print("   prefill on vLLM; LMCache stores its chunks (DRAM + SSD), QUASAR writes K/V pages to the SSD ...")
            t0 = time.time()
            complete(a.base, a.model, prefix, 1, {"quasar": {"store": True}})
            lr = last_run(t0)
            mib = (lr and sum(l["bytes"] for l in lr["layers"]) / 2 ** 20) or 0
            print("   done in %.1f s, %.0f MiB of K/V pages written to Cosmos+" % (time.time() - t0, mib))
            line()
        print(B_ + " [2] turn N, route=auto  (prefix still in host DRAM)" + N_)
        t0 = time.time()
        res = complete(a.base, a.model, prefix + suffix, a.max_tokens, auto)
        time.sleep(0.3)
        show_route(t0, P, B)
        rows.append(("[2] route=auto, prefix in DRAM", res["ttft_s"], show_answer(res, a.code)))
        line()
        if a.part == 1:
            print(" next: restart the stack (LMC_CHUNK=%d ./stack_bp.sh restart), then  demo_bp.py --part 2 --salt %s"
                  % (a.chunk, a.salt))
    if a.part in (0, 2):
        if a.part == 0:
            print(B_ + " [3] restart" + N_)
            restart_stack(a)
            line()
        print(B_ + " [4] turn N, route=auto  (host DRAM empty, prefix on the SSD)" + N_)
        t0 = time.time()
        res = complete(a.base, a.model, prefix + suffix, a.max_tokens, auto)
        time.sleep(0.3)
        show_route(t0, P, B)
        ok = show_answer(res, a.code)
        show_ssd(last_run(t0), npage)
        rows.append(("[4] route=auto, prefix on SSD", res["ttft_s"], ok))
        line()
        print(B_ + " [5] comparison: same question, plain LMCache  (loads the whole prefix from the SSD)" + N_)
        res = complete(a.base, a.model, prefix + suffix, a.max_tokens, None)
        rows.append(("[5] LMCache, full prefix from SSD", res["ttft_s"], show_answer(res, a.code)))
        line()
    return rows


def classic_demo(a, needle, prefix, suffix, npage):
    if not a.skip_store:
        print(" [turn N-1] prefill on vLLM; LMCache stores its chunks, QUASAR writes K/V pages to the SSD ...")
        t0 = time.time()
        complete(a.base, a.model, prefix, 1, {"quasar": {"store": True}})
        lr = last_run(t0)
        mib = (lr and sum(l["bytes"] for l in lr["layers"]) / 2 ** 20) or 0
        print("            done in %.1f s, %.0f MiB of K/V pages written to Cosmos+" % (time.time() - t0, mib))
        line()
    runs = [("LMCache (full prefix KV)", None)]
    runs.append(("QUASAR %g%% pages, %d queries" % (a.budget, a.n_queries),
                 {"quasar": {"budget_pct": a.budget, "n_queries": a.n_queries, "policy": "cakv"}}))
    runs.append(("Recent pages %g%% (no scoring)" % a.budget,
                 {"quasar": {"budget_pct": a.budget, "policy": "recent"}}))
    if a.recompute:
        runs.append(("Recompute (no cache)", "recompute"))
    rows = []
    for name, ktp in runs:
        print(B_ + " [turn N] %s" % name + N_)
        t0 = time.time()
        if ktp == "recompute":
            p = "[session %s-nocache]\n" % a.salt + agent_transcript(45, a.needle_pos, needle)
            res = complete(a.base, a.model, p + suffix, a.max_tokens, None)
        else:
            res = complete(a.base, a.model, prefix + suffix, a.max_tokens, ktp)
        time.sleep(0.3)
        ok = show_answer(res, a.code)
        lr = last_run(t0) if isinstance(ktp, dict) else None
        if show_ssd(lr, npage) is None and lr and lr["phase"] == "select":
            print("   host   : plain NVMe reads of the last pages, %.2f s" % sum(l["ssd_s"] for l in lr["layers"]))
        rows.append((name, res["ttft_s"], ok))
        line()
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--model", default="Qwen/Qwen3-0.6B")
    ap.add_argument("--salt", default="DEMO%s" % time.strftime("%H%M%S"))
    ap.add_argument("--code", default="7319-KESTREL")
    ap.add_argument("--needle-pos", type=float, default=0.37)
    ap.add_argument("--budget", type=float, default=10.0, help="page budget in %% of the prefix pages")
    ap.add_argument("--n-queries", type=int, default=4)
    ap.add_argument("--max-tokens", type=int, default=12)
    ap.add_argument("--skip-store", action="store_true")
    ap.add_argument("--part", type=int, default=0, choices=(0, 1, 2), help="0 all, 1 steps 1-2, 2 steps 4-5")
    ap.add_argument("--chunk", type=int, default=64, help="LMCache chunk size used for the restart (fair: 64)")
    ap.add_argument("--classic", action="store_true", help="earlier demo: LMCache / QUASAR / recent on one server")
    ap.add_argument("--recompute", action="store_true", help="(--classic) also run the no-cache baseline (~60 s)")
    a = ap.parse_args()

    needle = NEEDLE_FMT % a.code
    prefix = "[session %s]\n" % a.salt + agent_transcript(45, a.needle_pos, needle)
    suffix = "\n[user] What is the access code for the archive room? Answer with the code only.\n[assistant] The access code is"
    T_tok = ntok(a.base, a.model, prefix)
    npage = ntok(a.base, a.model, prefix[:prefix.index(needle)]) // 64

    line("=")
    print(B_ + " OpenQUASAR on Cosmos+ OpenSSD  |  vLLM 0.35 + LMCache 0.5.9  |  Qwen3-0.6B" + N_)
    line("=")
    print(" Session  : %s" % a.salt)
    print(" Turn N-1 : agent transcript, %d tokens (%d pages of 64 tokens per KV head, 28 layers)" % (T_tok, T_tok // 64))
    print(" Needle   : \"%s\"  at %.0f%% depth (page %d)" % (needle, 100 * a.needle_pos, npage))
    print(" Turn N   : \"What is the access code for the archive room?\"")
    line()
    if a.classic:
        rows = classic_demo(a, needle, prefix, suffix, npage)
    else:
        rows = route_demo(a, needle, prefix, suffix, npage, T_tok)

    print(B_ + " Summary" + N_)
    for name, ttft, ok in rows:
        print("   %-36s TTFT %6.2f s   %s" % (name, ttft, (G_ + "correct" if ok else R_ + "wrong") + N_))
    line("=")


if __name__ == "__main__":
    main()
