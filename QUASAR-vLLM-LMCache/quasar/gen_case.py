#!/usr/bin/env python3
"""Make a real-model CaKV test case on the dev PC (CPU only, no GPU needed).

Runs one prefill of  [prefix (previous turns, SSD-resident) | suffix (new turn)]  through an HF model,
and captures at decoder layer L:
  k.npy, v.npy : post-RoPE prefix keys/values, bf16 bits, [H_kv][T][128]   (what lives on the SSD)
  q.npy        : post-RoPE queries of 32 uniformly sampled suffix tokens, all GQA heads of each KV head,
                 bf16 bits, [H_kv][32*G][128]   (the firmware averages over the R = 32*G rows = mean over i and g)
  meta.json    : model, layer, T, G, sampled positions, page -> text snippet (for the demo)

  python gen_case.py --out cases/needle_L14 --layer 14
  python gen_case.py --prefix-file my_transcript.txt --suffix "..." --out cases/x

Only the model forward is used; the selection itself is done by cakv_ref / the firmware.
"""
import argparse
import json
import os
import sys

import numpy as np
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

DEFAULT_MODEL = "Qwen/Qwen2.5-1.5B-Instruct"   # head_dim 128, 2 KV heads, GQA 6
NEEDLE = "The access code for the archive room is 7319-KESTREL."


def default_prefix(n_filler_pages):
    """Agent-style transcript: many tool-call/observation turns, one of which holds the needle."""
    turns = []
    for i in range(n_filler_pages):
        turns.append(
            "[tool:search] query='inventory batch %d'\n[observation] Batch %d contains %d crates of item SKU-%04d, "
            "stored in aisle %d, shelf %d. Last audit by team %s found no discrepancies. Temperature log normal; "
            "humidity %d%%. Next audit scheduled in %d days.\n" % (
                i, i, 10 + i % 37, (i * 7919) % 10000, i % 23, i % 9, "ABCDEFG"[i % 7], 30 + i % 40, 5 + i % 60))
        if i == int(n_filler_pages * 0.37):
            turns.append("[tool:read_note] file='security.txt'\n[observation] %s Do not share it.\n" % NEEDLE)
    return "".join(turns)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--layer", type=int, default=-1, help="decoder layer (default: middle)")
    ap.add_argument("--prefix-file")
    ap.add_argument("--n-turns", type=int, default=120, help="synthetic transcript length if no --prefix-file")
    ap.add_argument("--suffix", default="\n[user] What is the access code for the archive room? Answer with the code only.\n[assistant]")
    ap.add_argument("--n-queries", type=int, default=32)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    tok = AutoTokenizer.from_pretrained(a.model)
    model = AutoModelForCausalLM.from_pretrained(a.model, torch_dtype=torch.bfloat16, attn_implementation="eager")
    model.eval()
    cfg = model.config
    hd = getattr(cfg, "head_dim", None) or cfg.hidden_size // cfg.num_attention_heads
    assert hd == 128, "firmware assumes head_dim 128 (got %d)" % hd
    Hq, Hkv = cfg.num_attention_heads, cfg.num_key_value_heads
    G = Hq // Hkv
    L = a.layer if a.layer >= 0 else cfg.num_hidden_layers // 2

    prefix = open(a.prefix_file, encoding="utf-8").read() if a.prefix_file else default_prefix(a.n_turns)
    pre_ids = tok(prefix, add_special_tokens=False)["input_ids"]
    suf_ids = tok(a.suffix, add_special_tokens=False)["input_ids"]
    T, S = len(pre_ids), len(suf_ids)
    ids = torch.tensor([pre_ids + suf_ids])

    attn = model.model.layers[L].self_attn
    cap = {}

    def pre_hook(mod, args, kwargs):
        hs = kwargs.get("hidden_states", args[0] if args else None)
        cos, sin = kwargs["position_embeddings"]
        q = mod.q_proj(hs).view(1, -1, Hq, hd)
        k = mod.k_proj(hs).view(1, -1, Hkv, hd)
        if hasattr(mod, "q_norm"):                     # Qwen3: per-head RMSNorm before RoPE
            q, k = mod.q_norm(q), mod.k_norm(k)
        q, k = q.transpose(1, 2), k.transpose(1, 2)    # [1,H,N,hd]
        v = mod.v_proj(hs).view(1, -1, Hkv, hd).transpose(1, 2)
        apply_rotary_pos_emb = sys.modules[type(mod).__module__].apply_rotary_pos_emb
        q, k = apply_rotary_pos_emb(q, k, cos, sin)
        cap["q"], cap["k"], cap["v"] = q[0], k[0], v[0]

    hnd = attn.register_forward_pre_hook(pre_hook, with_kwargs=True)
    with torch.no_grad():
        model(ids, use_cache=False)
    hnd.remove()

    bits = lambda t: t.to(torch.bfloat16).contiguous().view(torch.int16).numpy().view(np.uint16)  # noqa: E731
    K = bits(cap["k"][:, :T])                       # [Hkv,T,128]
    V = bits(cap["v"][:, :T])
    pos = np.unique(np.linspace(T, T + S - 1, num=min(a.n_queries, S)).round().astype(int))
    q = bits(cap["q"][:, pos])                      # [Hq,R,128]
    Q = q.reshape(Hkv, G, len(pos), hd).reshape(Hkv, G * len(pos), hd)   # head h*G+g belongs to KV head h

    os.makedirs(a.out, exist_ok=True)
    np.save(os.path.join(a.out, "k.npy"), K)
    np.save(os.path.join(a.out, "v.npy"), V)
    np.save(os.path.join(a.out, "q.npy"), Q)
    pages = [tok.decode(pre_ids[i:i + 64]) for i in range(0, T, 64)]
    needle_pages = [p for p, s in enumerate(pages) if "7319" in s or "KESTREL" in s]
    meta = {"model": a.model, "layer": L, "T": T, "S": S, "H_kv": Hkv, "G": G, "R": int(Q.shape[1]),
            "query_positions": pos.tolist(), "needle_pages": needle_pages, "pages_text": pages,
            "suffix": a.suffix, "source": "prefix-file" if a.prefix_file else "synthetic-agent-transcript"}
    json.dump(meta, open(os.path.join(a.out, "meta.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("case %s: T=%d (P=%d) S=%d Hkv=%d G=%d R=%d layer=%d needle_pages=%s"
          % (a.out, T, (T + 63) // 64, S, Hkv, G, Q.shape[1], L, needle_pages))


if __name__ == "__main__":
    main()
