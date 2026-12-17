#!/usr/bin/env python3
"""OpenQUASAR defense demo: vLLM + LMCache with  A. plain OpenSSD (LMCache L2)  vs  B. OpenQUASAR (in-SSD selection).

Both A and B start from the same situation: the previous turn's KV is NOT in host DRAM, only on the SSD (L2 hit).
The LMCache L1 (host DRAM) is emptied with LMCache's HTTP API before each request; nothing is read ahead of the
request (lmcache.mp.eager_prefetch is off), so every SSD read is inside the measured time.

  step 0  turn 0: short user request, the agent's tool outputs fill a long context (~8K tokens). Stored once:
          LMCache writes its 64-token chunks to the SSD (for A), QUASAR writes 16 KiB K/V pages (for B).
  step 1  turn 1, cache lookup: chain-hashed 64-token chunks (A) / QUASAR prefix index (B)
  step 2A A: NVMe Read of every chunk -> host DRAM -> vLLM blocks
  step 2B B: per layer, query to the SSD (0x81), in-SSD selection (0x84), selected K/V only to the host (0x82)
  step 3  host compute: attention over the whole prefix (A) vs over the selected pages (B)

Stack (experiment PC):  LMC_CHUNK=64 MAX_LEN=8192 ./stack_bp.sh restart
  ~/qenv/bin/python demo_ab.py --salt DEMOAB1 --store-only     # store turn 0 once
  ~/qenv/bin/python demo_ab.py --salt DEMOAB1                  # steps 1-3
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bp_client import NEEDLE_FMT, agent_transcript, complete, last_route, last_run, ntok  # noqa: E402

B_, G_, R_, C_, Y_, D_, N_ = "\033[1m", "\033[32m", "\033[31m", "\033[36m", "\033[33m", "\033[2m", "\033[0m"
MiB = 2 ** 20
L_LAYERS, H_KV, D_HEAD, PAGE_TOK, PAGE_BYTES = 28, 8, 128, 64, 16384     # Qwen3-0.6B, bf16
CHUNK_BYTES = L_LAYERS * 2 * H_KV * PAGE_TOK * D_HEAD * 2                # one LMCache chunk object = 7 MiB
RW_CMD = 256 * 1024                                                     # quasar_host.RW_CHUNK (NVMe Read 0x02)
ACT_CMD = 4096                                                          # 0x81 / 0x82 limit per command
G_HEADS = 2                                                             # Q heads per KV head (16 / 8)


def line(c="-"):
    print(D_ + c * 92 + N_)


def head(s):
    print(B_ + s + N_)


def clear_l1(timeout=120):
    """Empty LMCache L1 (host DRAM).  Objects still being written to L2 are locked and survive a clear (right after
    a store the write-through to the SSD takes several seconds), so repeat until the server reports none left."""
    t_end = time.time() + timeout
    while True:
        t0 = time.time()
        req = urllib.request.Request("http://127.0.0.1:8080/cache/clear", data=b'{"tier":"l1"}',
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            json.load(r)
        time.sleep(0.3)
        msg = [l for l in server_log(t0) if "L1Manager: cleared" in l]
        m = re.search(r"(\d+) locked objects and (\d+) staging objects remaining", msg[-1]) if msg else None
        if m and m.group(1) == "0" and m.group(2) == "0":
            return "ok (host DRAM cache empty)"
        if time.time() > t_end:
            return "NOT EMPTY: " + (msg[-1] if msg else "no server reply")
        time.sleep(1.0)


def server_log(since):
    """LMCache server log lines since `since` (wall clock)."""
    out = subprocess.run(["sudo", "-n", "docker", "logs", "--since", str(int(since) - 1), "lmc-server"],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode(errors="replace")
    return [re.sub(r"\x1b\[[0-9;]*m", "", l) for l in out.splitlines()]


def tpot(res):
    w = res.get("w_toks") or []
    return (w[-1] - w[0]) / (len(w) - 1) if len(w) > 1 else float("nan")


def show_answer(res, code):
    ok = code in res["output"]
    print("   answer   : %s%r%s  (%s)" % (G_ if ok else R_, res["output"].split("\n")[0][:60], N_,
                                         "correct" if ok else "WRONG"))
    return ok


def page_grid(sel, P, needle_page, L):
    """8 KV heads x P pages of one layer: # selected, N = needle page selected, ^ marks the needle column."""
    print("   layer %d, selected pages per KV head (%s#%s selected, %sN%s needle page selected):"
          % (L, C_, N_, G_, N_))
    for h, pages in enumerate(sel):
        s = set(pages)
        row = "".join((G_ + "N" + N_) if (p in s and p == needle_page) else (C_ + "#" + N_) if p in s else D_ + "." + N_
                      for p in range(P))
        print("   head %d |%s|" % (h, row))
    print("          " + " " * needle_page + Y_ + "^ needle (page %d)" % needle_page + N_)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--model", default="Qwen/Qwen3-0.6B")
    ap.add_argument("--salt", default="DEMOAB%s" % time.strftime("%H%M"))
    ap.add_argument("--turns", type=int, default=112, help="tool observations in turn 0 (112 -> ~8K tokens)")
    ap.add_argument("--code", default="7319-KESTREL")
    ap.add_argument("--needle-pos", type=float, default=0.37)
    ap.add_argument("--budget", type=float, default=20.0, help="QUASAR page budget, %% of prefix pages (thesis 20)")
    ap.add_argument("--n-queries", type=int, default=32, help="QUASAR query tokens (thesis 32)")
    ap.add_argument("--max-tokens", type=int, default=24)
    ap.add_argument("--store-only", action="store_true", help="run turn 0 only (before the talk)")
    ap.add_argument("--store", action="store_true", help="run turn 0 live, then steps 1-3")
    ap.add_argument("--grid-layer", type=int, default=14)
    a = ap.parse_args()

    needle = NEEDLE_FMT % a.code
    user0 = ("[user] Hi! Could you check the warehouse inventory logs and the security notes for me? "
             "I may ask about them later.\n[assistant] Sure, I'll go through the tools now.\n")
    prefix = "[session %s]\n" % a.salt + user0 + agent_transcript(a.turns, a.needle_pos, needle)
    # the new turn must have >= 32 tokens so that the thesis setting really samples 32 query tokens
    suffix = ("\n[user] Thanks for going through all of that. I am heading to the archive room this afternoon and "
              "I need one thing from the security notes. What is the access code for the archive room? "
              "Answer with the code only.\n[assistant] The access code is")
    n_prefix = ntok(a.base, a.model, prefix)
    needle_page = ntok(a.base, a.model, prefix[:prefix.index(needle)]) // PAGE_TOK
    T = (n_prefix - 1) // PAGE_TOK * PAGE_TOK            # stored: whole 64-token pages
    P = T // PAGE_TOK
    Bp = max(1, min(P, int(math.ceil(P * a.budget / 100.0))))

    line("=")
    head(" OpenQUASAR demo  |  vLLM 0.35 + LMCache 0.5.9 + Cosmos+ OpenSSD  |  Qwen3-0.6B (28 layers, 8 KV heads)")
    print(" A = LMCache + OpenSSD (L2)      B = LMCache + OpenQUASAR (in-SSD KV selection, %d queries, %g%%)"
          % (a.n_queries, a.budget))
    line("=")

    # ------------------------------------------------------------------ step 0
    head(" [0] Turn 0: user asks, the agent calls tools; the context grows to %d tokens" % n_prefix)
    print("   " + user0.replace("\n", "\n   ").rstrip())
    print(D_ + "   [tool:search] ... x%d observations (one of them: \"%s\")" % (a.turns, needle) + N_)
    if a.store or a.store_only:
        t0 = time.time()
        complete(a.base, a.model, prefix, 1, {"quasar": {"store": True}})
        lr = last_run(t0)
        mib = (lr and sum(l["bytes"] for l in lr["layers"]) / MiB) or 0
        print("   prefill done in %.0f s" % (time.time() - t0))
        print("   stored for A: LMCache %d chunks x 64 tokens -> OpenSSD (L2), %d MiB [Analytical]"
              % (T // PAGE_TOK, T // PAGE_TOK * CHUNK_BYTES // MiB))
        print("   stored for B: QUASAR K/V pages -> OpenSSD, %d layers x %d heads x %d pages x (K,V) x 16 KiB = %.0f MiB"
              % (L_LAYERS, H_KV, P, mib))
    else:
        print(D_ + "   (stored before the talk with --store-only)" + N_)
    line()
    if a.store_only:
        return

    msg = prefix + suffix
    n_prompt = ntok(a.base, a.model, msg)
    print(B_ + " Turn 1: " + N_ + "\"What is the access code for the archive room?\"  (prompt %d tokens)" % n_prompt)
    line()

    # ------------------------------------------------------------------ step 1
    head(" [1] Cache lookup (same prompt for A and B)")
    print("   LMCache key per 64-token chunk: hash_i = blake3(hash_{i-1} || tokens[64i : 64i+64])  (rolling prefix hash)")
    print("   -> chunk i matches only if every token before it matches; %d full chunks = %d tokens, %d tokens recomputed"
          % (T // PAGE_TOK, T, n_prompt - T))
    print("   A: chunk hashes -> L1 (host DRAM) -> L2 index (OpenSSD: key -> LBA extent of the 7 MiB chunk object)")
    print("   B: chunk hashes -> L1 only (no L2 read); then the QUASAR index: stored prefix of %d tokens, "
          "%d pages/head/layer" % (T, P))
    print(D_ + "      (prototype: B's index compares the token ids of one stored prefix; KV is stored twice, "
          "see INTEGRATION 3/6)" + N_)
    line()

    # ------------------------------------------------------------------ step 2A
    head(" [2-A] A: LMCache loads the whole prefix KV from the OpenSSD")
    print("   L1 cleared: %s" % clear_l1())
    tA = time.time()
    resA = complete(a.base, a.model, msg, a.max_tokens, None)
    time.sleep(0.5)
    load = [l for l in server_log(tA) if "[COSMOS-L2] LOAD" in l]
    pref = [l for l in server_log(tA) if "Prefetch request completed" in l]
    m = re.search(r"LOAD (\d+) obj, ([\d.]+) MiB in ([\d.]+) s", load[-1]) if load else None
    if m:
        nobj, mib, s = int(m.group(1)), float(m.group(2)), float(m.group(3))
        print("   lookup   : %s" % (re.search(r"\d+/\d+ retained keys \([^)]*\)", pref[-1]).group(0) if pref else "?"))
        print("   SSD cmds : NVMe Read (0x02) x %d, 256 KiB each [Analytical]" % math.ceil(mib * MiB / RW_CMD))
        print("   in SSD   : FTL lookup -> NAND page reads -> DMA to host (no computation in the SSD)")
        print("   to host  : %s%d chunks, %.0f MiB in %.2f s%s (%.0f MiB/s) into host DRAM, then copied into vLLM blocks"
              % (Y_, nobj, mib, s, N_, mib / s))
    print("   TTFT     : %s%.2f s%s" % (B_, resA["ttft_s"], N_))
    okA = show_answer(resA, a.code)
    line()

    # ------------------------------------------------------------------ step 2B
    head(" [2-B] B: OpenQUASAR selects the important pages inside the SSD, per layer")
    print("   L1 cleared: %s" % clear_l1())
    tB = time.time()
    resB = complete(a.base, a.model, msg, a.max_tokens,
                    {"quasar": {"route": "auto", "budget_pct": a.budget, "n_queries": a.n_queries, "policy": "cakv"}})
    time.sleep(0.5)
    for r in last_route(tB):
        print("   route    : L1 hit %d tokens, prefix %d tokens on the SSD -> %s" % (r["l1_hit_tok"], r["T"], r["decision"]))
    lr = last_run(tB)
    okB = show_answer(resB, a.code)
    if lr and lr["phase"] == "select":
        Ls = lr["layers"]
        R = Ls[0].get("R", 0)
        sm = lambda k: sum(l.get(k, 0) for l in Ls) / 1e6
        qb, kvb = Ls[0].get("q_bytes", 0), Ls[0].get("kv_bytes", 0)
        print("   per layer, before its attention (x %d layers):" % len(Ls))
        nq = R // G_HEADS
        print("     0x81 query write : %d query rows per KV head = %d new-turn tokens x %d Q heads, %d KiB = %d cmds%s"
              % (R, nq, G_HEADS, qb // 1024, math.ceil(qb / ACT_CMD),
                 "" if nq >= a.n_queries else "  (the new turn has only %d tokens: all are used)" % nq))
        print("     0x84 CaKV        : one command, on the Cortex-A9 (1 GHz, NEON)")
        print("        K scan  %6.2f s  all %d K pages of the layer (%d heads x %d) from NAND"
              % (sm("us_kread"), H_KV * P, H_KV, P))
        print("        Q.K^T   %6.2f s  logits for %d rows x %d tokens per head" % (sm("us_logit"), R, T))
        print("        softmax %6.2f s  softmax, mean over rows, max-pool 7, page mean -> one score per page"
              % sm("us_softmax_pool"))
        print("        top-k   %6.3f s  %d of %d pages per KV head" % (sm("us_topk"), Bp, P))
        print("        V read  %6.2f s  only the %d selected V pages from NAND" % (sm("us_vread"), H_KV * Bp))
        print("        gather  %6.2f s  selected K/V into the output buffer" % sm("us_gather"))
        print("     0x82 read        : header (selection) + selected K/V %d KiB = %d cmds"
              % (kvb // 1024, math.ceil(kvb / ACT_CMD) + 2))
        print("   NAND page reads    : %d (K %d + V %d)" % (sum(l.get("nand_reads", 0) for l in Ls),
                                                          len(Ls) * H_KV * P, len(Ls) * H_KV * Bp))
        print("   to host            : %s%.0f MiB%s of selected K/V in %.2f s" % (Y_, sum(l.get("kv_bytes", 0) for l in Ls) / MiB,
                                                                       N_, sum(l.get("h_kvread_s", 0) for l in Ls)))
        hit = sum(1 for l in Ls if any(needle_page in h for h in l["sel"]))
        print("   needle page chosen : %d of %d layers" % (hit, len(Ls)))
        g = [l for l in Ls if l["L"] == a.grid_layer]
        if g:
            page_grid(g[0]["sel"], P, needle_page, a.grid_layer)
    print("   TTFT     : %s%.2f s%s" % (B_, resB["ttft_s"], N_))
    line()

    # ------------------------------------------------------------------ step 3
    head(" [3] Host: what vLLM computes with the prefix KV")
    kvA = T // PAGE_TOK * CHUNK_BYTES / MiB
    kvB = L_LAYERS * 2 * H_KV * Bp * PAGE_BYTES / MiB
    new = n_prompt - T
    print("   %-34s %-26s %-26s" % ("", "A  LMCache + OpenSSD", "B  OpenQUASAR"))
    print("   %-34s %-26s %-26s" % ("prefix KV moved to the host", "%.0f MiB (100%%)" % kvA, "%.0f MiB (%g%%)" % (kvB, a.budget)))
    print("   %-34s %-26s %-26s" % ("prefix blocks per KV head", "%d (all)" % P, "%d (selected; head-specific)" % Bp))
    print("   %-34s %-26s %-26s" % ("attention length (seq_len)", "%d = %d + %d new" % (T + new, T, new),
                                    "%d = %d + %d new" % (Bp * PAGE_TOK + new, Bp * PAGE_TOK, new)))
    print("   %-34s %-26s %-26s" % ("TTFT", "%.2f s" % resA["ttft_s"], "%.2f s" % resB["ttft_s"]))
    print("   %-34s %-26s %-26s" % ("time per output token", "%.1f ms" % (1000 * tpot(resA)), "%.1f ms" % (1000 * tpot(resB))))
    print("   %-34s %-26s %-26s" % ("answer", "correct" if okA else "WRONG", "correct" if okB else "WRONG"))
    dA, dB = tpot(resA), tpot(resB)
    if dA > dB:
        k = (resB["ttft_s"] - resA["ttft_s"]) / (dA - dB)
        print(D_ + "   B's reply catches up with A's from output token ~%.0f [Modeled from the TTFT and TPOT above]" % max(1, k) + N_)
    print(D_ + "   vLLM still allocates blocks for the whole prompt in both cases: less data moved and shorter attention,"
          " not less KV memory." + N_)
    line("=")


if __name__ == "__main__":
    main()
