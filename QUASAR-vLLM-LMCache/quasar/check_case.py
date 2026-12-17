#!/usr/bin/env python3
"""Offline [Modeled] check of a case on the dev PC: run the reference selection (same arithmetic as the firmware)
and report where the needle pages rank per KV head and at several budgets.

  python check_case.py cases/needle_L14
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cakv_ref as ref  # noqa: E402

d = sys.argv[1]
meta = json.load(open(os.path.join(d, "meta.json"), encoding="utf-8"))
K, Q = np.load(os.path.join(d, "k.npy")), np.load(os.path.join(d, "q.npy"))
H, T, _ = K.shape
P = ref.num_pages(T)
ex = ref.select_exact(K, Q, P)          # B = P -> full ranking
f64 = ref.select_fp64(K, Q, P)
print("case %s  model %s layer %d  T=%d P=%d H_kv=%d R=%d" % (d, meta["model"], meta["layer"], T, P, H, Q.shape[1]))
print("needle pages:", meta.get("needle_pages"))
for h in range(H):
    order = np.argsort(-ex["scores"][h], kind="stable")
    ranks = [int(np.where(order == p)[0][0]) + 1 for p in meta.get("needle_pages", [])]
    print("  head %d: needle rank(s) %s of %d   top5 pages %s" % (h, ranks, P, order[:5].tolist()))
for pct in (5, 10, 20, 30):
    B = max(1, int(np.ceil(P * pct / 100)))
    sel = ref.select_exact(K, Q, B)["sel"]
    hit = [bool(set(meta.get("needle_pages", [])) & set(s)) for s in sel.tolist()]
    print("  budget %2d%% (B=%3d): needle selected per head %s" % (pct, B, hit))
print("fp32-exact vs fp64 full-ranking top-20%% agreement: %.3f" % np.mean([
    len(set(np.argsort(-ex["scores"][h])[:max(1, P // 5)]) & set(np.argsort(-f64["scores"][h])[:max(1, P // 5)])) / max(1, P // 5)
    for h in range(H)]))
