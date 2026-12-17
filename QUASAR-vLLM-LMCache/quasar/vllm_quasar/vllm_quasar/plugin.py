# SPDX-License-Identifier: Apache-2.0
"""
OpenQUASAR vLLM plugin (stage B): per-layer in-SSD KV page selection with CaKV on Cosmos+.

Loaded by vLLM through the `vllm.general_plugins` entry point (no vLLM source change). It wraps
Qwen3Attention.forward:

  mode "capture": the previous turns (prefix, T tokens) are prefilled normally; at every layer the
                  post-RoPE K and V are also written to the Cosmos+ in the firmware page layout
                  ([H][P][64][128] bf16, one 16 KiB page = one FTL slice) with standard NVMe writes.
  mode "quasar":  the new turn (suffix, S tokens) is sent alone. Positions are shifted by T so the
                  suffix follows the original prefix (K keeps its original RoPE). At every layer:
                  up to 32 uniformly sampled suffix queries (all GQA heads) are uploaded (0x81), CaKV
                  (0x84) scores all prefix pages inside the SSD and returns the top-B pages per KV head
                  (0x82); attention = softmax over [selected prefix pages | causal suffix]. Decode steps
                  reuse the per-turn selection ("shorter prefix for the current turn").
  policy "recent": baseline for comparison - page 0 + the most recent B-1 pages, read with plain
                  NVMe reads (no in-SSD scoring).

Control: the client writes QUASAR_CTL (JSON: nonce, mode, expect_tokens, budget_pct, n_queries, policy).
A forward pass is handled only if its token count == expect_tokens (so vLLM warm-up/profiling runs
are ignored). Single concurrent request (functional prototype).
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import time

import numpy as np
import torch

CTL = os.environ.get("QUASAR_CTL", "/state/quasar_ctl.json")
SESSION = os.environ.get("QUASAR_SESSION", "/state/quasar_session.json")
LASTRUN = os.environ.get("QUASAR_LASTRUN", "/state/quasar_last_run.json")
KBASE = int(os.environ.get("QUASAR_KBASE", str(0x00400000)))     # 16 GiB
VBASE = int(os.environ.get("QUASAR_VBASE", str(0x00800000)))     # 32 GiB
PMAX = 64                                                         # page slots per head per layer (4096 tokens)

_S = {"mode": "off", "nonce_done": set(), "dev": None, "cache": {}, "run": None}


def _log(msg):
    sys.stderr.write("[QUASAR] %s\n" % msg)
    sys.stderr.flush()


def _dev():
    if _S["dev"] is None:
        sys.path.insert(0, os.environ.get("QUASAR_DIR", "/quasar"))
        import quasar_host as qh
        _S["qh"] = qh
        import cakv_ref as ref
        _S["ref"] = ref
        _S["dev"] = qh.Cosmos(qh.find_cosmos(None, False))
        _log("opened %s (%s)" % (_S["dev"].dev, qh.sysfs_model(_S["dev"].dev)))
    return _S["dev"]


def _bits(t):          # tensor -> bf16 bits as numpy uint16
    return t.to(torch.bfloat16).contiguous().view(torch.int16).cpu().numpy().view(np.uint16)


def _bf16(a):          # numpy uint16 -> bf16 tensor
    return torch.from_numpy(np.ascontiguousarray(a).view(np.int16)).view(torch.bfloat16)


def _layer_idx(mod):
    if not hasattr(mod, "_quasar_layer"):
        m = re.search(r"layers\.(\d+)\.", getattr(mod.attn, "layer_name", ""))
        mod._quasar_layer = int(m.group(1)) if m else -1
    return mod._quasar_layer


def _begin_pass(num_tokens):
    """Called at layer 0. Decide what this forward pass is."""
    if num_tokens == 1:
        return  # decode step: keep the mode of the last handled prefill
    _S["mode"] = "off"
    try:
        with open(CTL) as f:
            ctl = json.load(f)
    except Exception:
        return
    if ctl.get("nonce") in _S["nonce_done"] or int(ctl.get("expect_tokens", -1)) != num_tokens:
        return
    _S["nonce_done"].add(ctl.get("nonce"))
    _S["ctl"] = ctl
    _S["mode"] = ctl.get("mode", "off")
    _S["cache"] = {}
    _S["run"] = {"nonce": ctl.get("nonce"), "mode": _S["mode"], "tokens": num_tokens, "t0": time.time(),
                 "layers": []}
    if _S["mode"] == "quasar":
        with open(SESSION) as f:
            _S["sess"] = json.load(f)
    _log("pass start: mode=%s tokens=%d ctl=%s" % (_S["mode"], num_tokens, ctl))


def _end_pass(nlayers_hint):
    run = _S["run"]
    run["wall_s"] = round(time.time() - run["t0"], 3)
    with open(LASTRUN, "w") as f:
        json.dump(run, f, indent=1)
    _log("pass end: mode=%s wall %.2f s" % (run["mode"], run["wall_s"]))


def _capture(mod, L, k, v, positions):
    dev = _dev()
    ref = _S["ref"]
    T = k.shape[0]
    H, D = mod.num_kv_heads, mod.head_dim
    P = ref.num_pages(T)
    assert P <= PMAX, "prefix longer than %d tokens" % (PMAX * 64)
    lstride = H * PMAX * 4
    kb, vb = KBASE + L * lstride, VBASE + L * lstride
    Kh = _bits(k.view(T, H, D).transpose(0, 1))        # [H, T, D]
    Vh = _bits(v.view(T, H, D).transpose(0, 1))
    t0 = time.perf_counter()
    dev.write(kb, ref.kv_to_pages(Kh))
    dev.write(vb, ref.kv_to_pages(Vh))
    _S["run"]["layers"].append({"L": L, "write_s": round(time.perf_counter() - t0, 4), "bytes": 2 * H * P * ref.PAGE_BYTES})
    if L == 0:
        _S["sess_new"] = {"T": T, "H": H, "D": D, "P": P, "G": mod.num_heads // H, "kbase": KBASE, "vbase": VBASE,
                          "lstride": lstride, "pmax": PMAX, "nlayers": 0}
    _S["sess_new"]["nlayers"] = L + 1


def _select(mod, L, q):
    """Return (Kp [H, B*64, D] bf16, Vp, valid [H, B*64] bool, info) for this layer."""
    dev = _dev()
    ref, ss, ctl = _S["ref"], _S["sess"], _S["ctl"]
    T, H, D, P, G = ss["T"], ss["H"], ss["D"], ss["P"], ss["G"]
    kb, vb = ss["kbase"] + L * ss["lstride"], ss["vbase"] + L * ss["lstride"]
    B = max(1, min(P, int(math.ceil(P * float(ctl.get("budget_pct", 20)) / 100.0))))
    policy = ctl.get("policy", "cakv")
    info = {"L": L, "B": B, "policy": policy}
    t0 = time.perf_counter()
    if policy == "cakv":
        S = q.shape[0]
        nq = min(int(ctl.get("n_queries", 32)), S)
        idx = np.unique(np.linspace(0, S - 1, nq).round().astype(int))
        qs = q.view(S, H * G, D)[idx]                                   # [n, Hq, D]
        Q = qs.view(len(idx), H, G, D).permute(1, 2, 0, 3).reshape(H, G * len(idx), D)  # [H, R, D]
        qb = _bits(Q.to(torch.bfloat16))
        dev.act_write(0, ref.query_bytes(qb))
        cmd = ref.CakvCmd(q_off=0, out_off=0, k_lba=kb, v_lba=vb, T=T, H=H, R=qb.shape[1], B=B, pool=7)
        dev.cakv(cmd)
        hs = dev.act_read(0, 0x2000)
        hdr = ref.parse_header(hs)
        if hdr["magic"] != ref.CAKV_MAGIC or hdr["status"] != 0:
            raise RuntimeError("CaKV failed at layer %d: %s" % (L, hdr))
        sel = np.frombuffer(hs, dtype="<u2", count=H * B, offset=ref.OUT_SEL_OFF).reshape(H, B).astype(np.int64)
        kv = dev.act_read(ref.OUT_KV_OFF, 2 * H * B * ref.PAGE_BYTES)
        arr = np.frombuffer(kv, dtype="<u2").reshape(2, H, B, 64, D)
        Kp, Vp = arr[0], arr[1]
        info.update({k: hdr[k] for k in ("us_kread", "us_logit", "us_softmax_pool", "us_topk", "us_vread",
                                          "us_gather", "us_total", "nand_reads", "dram_hits")})
        info["R"] = int(qb.shape[1])
    else:  # "recent": page 0 + last B-1 pages, plain NVMe reads (same pages for every head)
        pages = sorted(set([0] + list(range(max(1, P - (B - 1)), P))))[:B]
        sel = np.tile(np.array(pages, dtype=np.int64), (H, 1))
        Kp = np.zeros((H, len(pages), 64, D), np.uint16)
        Vp = np.zeros_like(Kp)
        for h in range(H):
            for j, p in enumerate(pages):
                Kp[h, j] = np.frombuffer(dev.read(kb + (h * P + p) * 4, ref.PAGE_BYTES), "<u2").reshape(64, D)
                Vp[h, j] = np.frombuffer(dev.read(vb + (h * P + p) * 4, ref.PAGE_BYTES), "<u2").reshape(64, D)
        B = len(pages)
    info["host_s"] = round(time.perf_counter() - t0, 4)
    info["sel"] = sel.tolist()
    tok = sel[:, :, None] * 64 + np.arange(64)[None, None, :]            # [H, B, 64] absolute token ids
    valid = torch.from_numpy((tok < T).reshape(H, B * 64))
    Kt = _bf16(Kp.reshape(H, B * 64, D))
    Vt = _bf16(Vp.reshape(H, B * 64, D))
    return Kt, Vt, valid, info


def _attend(mod, q, ent, n_new):
    """q [n_new, Hq*D]; attend over selected prefix + suffix cache (last n_new rows are the new tokens)."""
    H, D = mod.num_kv_heads, mod.head_dim
    G = mod.num_heads // H
    Ks, Vs = ent["Ks"], ent["Vs"]                         # [H, n_all, D]
    n_all = Ks.shape[1]
    Q = q.view(n_new, H * G, D).transpose(0, 1).float()   # [Hq, n, D]
    Kp = ent["Kp"].float().repeat_interleave(G, 0)        # [Hq, Lp, D]
    Vp = ent["Vp"].float().repeat_interleave(G, 0)
    valid = ent["valid"].repeat_interleave(G, 0)          # [Hq, Lp]
    Kc = Ks.float().repeat_interleave(G, 0)
    Vc = Vs.float().repeat_interleave(G, 0)
    sp = torch.matmul(Q, Kp.transpose(1, 2)) * mod.scaling
    sp = sp.masked_fill(~valid[:, None, :], float("-inf"))
    sc = torch.matmul(Q, Kc.transpose(1, 2)) * mod.scaling
    qpos = torch.arange(n_all - n_new, n_all)[:, None]
    sc = sc.masked_fill(torch.arange(n_all)[None, :] > qpos, float("-inf"))
    w = torch.softmax(torch.cat([sp, sc], dim=-1), dim=-1)
    out = torch.matmul(w[..., :Kp.shape[1]], Vp) + torch.matmul(w[..., Kp.shape[1]:], Vc)
    return out.transpose(0, 1).reshape(n_new, H * G * D).to(q.dtype)


def _make_forward(orig_forward):
    def forward(self, positions, hidden_states):
        L = _layer_idx(self)
        n = hidden_states.shape[0]
        if L == 0:
            _begin_pass(n)
        mode = _S["mode"]
        if mode == "off" or (mode == "capture" and n == 1):
            return orig_forward(self, positions, hidden_states)

        qkv, _ = self.qkv_proj(hidden_states)
        q, k, v = qkv.split([self.q_size, self.kv_size, self.kv_size], dim=-1)
        if self.qk_norm:
            q = self.q_norm(q.view(*q.shape[:-1], -1, self.head_dim)).view(q.shape)
            k = self.k_norm(k.view(*k.shape[:-1], -1, self.head_dim)).view(k.shape)

        if mode == "capture":
            q, k = self.rotary_emb(positions, q, k)
            _capture(self, L, k, v, positions)
            out = self.attn(q, k, v)
            if L == _S.get("nlayers_model", -2):
                _finish_capture()
            output, _ = self.o_proj(out)
            return output

        # mode == "quasar"
        T = _S["sess"]["T"]
        q, k = self.rotary_emb(positions + T, q, k)
        H, D = self.num_kv_heads, self.head_dim
        ks = k.view(n, H, D).transpose(0, 1)
        vs = v.view(n, H, D).transpose(0, 1)
        ent = _S["cache"].get(L)
        if ent is None:                                   # prefill of the new turn: select once per layer
            Kp, Vp, valid, info = _select(self, L, q)
            ent = {"Kp": Kp, "Vp": Vp, "valid": valid, "Ks": ks, "Vs": vs}
            _S["cache"][L] = ent
            _S["run"]["layers"].append(info)
        else:                                             # decode step: append to the suffix cache
            ent["Ks"] = torch.cat([ent["Ks"], ks], 1)
            ent["Vs"] = torch.cat([ent["Vs"], vs], 1)
        out = _attend(self, q, ent, n)
        if n > 1 and L == _S["sess"]["nlayers"] - 1:
            _end_pass(L + 1)
        output, _ = self.o_proj(out)
        return output
    return forward


def _finish_capture():
    with open(SESSION, "w") as f:
        json.dump(_S["sess_new"], f, indent=1)
    _end_pass(_S["sess_new"]["nlayers"])
    _S["mode"] = "off"


def register():
    try:
        from vllm.model_executor.models import qwen3
    except Exception as e:  # pragma: no cover
        _log("qwen3 not importable: %s" % e)
        return
    if getattr(qwen3.Qwen3Attention, "_quasar_patched", False):
        return
    orig = qwen3.Qwen3Attention.forward
    qwen3.Qwen3Attention.forward = _make_forward(orig)
    qwen3.Qwen3Attention._quasar_patched = True
    _S["nlayers_model"] = int(os.environ.get("QUASAR_NLAYERS", "28")) - 1
    _log("Qwen3Attention.forward patched (pid %d)" % os.getpid())
