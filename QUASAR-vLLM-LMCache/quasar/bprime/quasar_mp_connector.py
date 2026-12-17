# SPDX-License-Identifier: Apache-2.0
"""
OpenQUASAR B' : QUASAR as a small delta on the vLLM + LMCache (MP) + Cosmos+ baseline.

Baseline (stage A, unchanged here): vLLM 0.35 CPU, LMCacheMPConnector, LMCache MP server with the
CosmosL2Adapter.  This file adds ONE connector class, `QuasarMPConnector(LMCacheMPConnector)`, loaded
with kv_connector_module_path.  No vLLM source file is modified.  LMCache gets one 9-line patch (an L1-only
lookup hint, host/lmcache_patches/0001), used only by route="auto" requests.

What the subclass changes (everything else is inherited):

 (1) STORE, turn N-1.  Request carries kv_transfer_params {"quasar": {"store": true}}.  In
     save_kv_layer (called by vLLM after every attention layer) the worker also writes this layer's
     prefix KV from vLLM's paged cache to Cosmos+ in the in-SSD page layout
     ([H][P][64 tok][128] bf16 per layer, one 16 KiB page = one FTL slice; block_size 64 makes one
     vLLM block of one head == one page).  LMCache stores its own chunks as usual.

 (2b) ROUTE, turn N, {"quasar": {"route": "auto", ...}}: the request first asks LMCache which prefix chunks are in
     L1 (host DRAM) without touching L2; an L1 hit stays on the LMCache path, a prefix found only on the SSD goes
     to (2)/(3).  See _q_route_auto.  This needs one small LMCache patch (host/lmcache_patches/0001).

 (2) LOOKUP, turn N.  Request carries {"quasar": {"budget_pct": b}}.  If its prompt starts with the
     stored prefix (T tokens), get_num_new_matched_tokens reports T tokens as externally computed
     (sync, no LMCache retrieve: the full prefix KV is NOT moved).  LMCache STORE ops for this
     request are dropped (its first blocks will hold the compacted selection).

 (3) PER-LAYER SELECTION, turn N prefill.  In wait_for_layer_load (vLLM calls it right before each
     attention layer) the worker takes this layer's post-RoPE query rows of the new turn, sends them
     to the SSD (0x81), runs CaKV in the SSD (0x84: scores all T prefix tokens, top-B pages per KV
     head) and reads back only the selected K/V pages (0x82), which it copies into the request's
     first B paged blocks.  The attention metadata (seq_lens, block_table, scheduler metadata) is
     shortened to [B selected pages | rest of the prompt]; vLLM's own paged attention kernel then
     runs unchanged.  Decode steps reuse the selection (metadata shortened again every step).

Query hook: vLLM 0.35 does not pass the query to the connector, so the module wraps
Attention.forward to remember each layer's query tensor (LMCache's experimental Q-capture feature
needs the same thing, but after attention).

Limitations (prototype): one request at a time (--max-num-seqs 1), whole prompt in one step
(--max-num-batched-tokens >= prompt), --block-size 64, one stored prefix (single slot index).
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import time
from typing import Any

import numpy as np
import torch

from lmcache.integration.vllm import lmcache_mp_connector as _lmc
from lmcache.integration.vllm.lmcache_mp_connector import LMCacheMPConnector
from vllm.distributed.kv_transfer.kv_connector.v1.base import KVConnectorRole

STATE = os.environ.get("QUASAR_STATE", "/state")
INDEX = os.path.join(STATE, "quasar_bp_index.json")
LASTRUN = os.path.join(STATE, "quasar_bp_last.json")
KBASE = int(os.environ.get("QUASAR_KBASE", str(0x00400000)))   # 16 GiB (LMCache L2 region starts at 64 GiB)
VBASE = int(os.environ.get("QUASAR_VBASE", str(0x00800000)))   # 32 GiB
# page slots per head per layer (= max prefix pages).  Was 64 (4,096 tokens) up to LOG #66; 256 since #67 (16,384
# tokens).  Only the per-layer stride of a NEW store changes (it is saved in the index); a stored index keeps its own.
# Firmware limit at 20%: B <= 63 pages/head (16 MiB OFMAP), i.e. about 315 prefix pages.
PMAX = int(os.environ.get("QUASAR_PMAX", "256"))
PAGE_TOK = 64


def _log(msg):
    sys.stderr.write("[QUASAR-B'] %s\n" % msg)
    sys.stderr.flush()


# --------------------------------------------------------------------------- latency timeline (measurement only)
# On only if $STATE/timeline exists when the process starts.  Every event carries wall-clock time.time(), so the
# scheduler process, the worker process, the LMCache server log and the client share one clock.  Nothing here
# changes what the connector does.
TLDIR = os.path.join(STATE, "timeline")
_TL_ON = os.path.isdir(TLDIR)
_TLBUF: list = []


def _tl(ev, **kw):
    if _TL_ON:
        kw["t"] = time.time()
        kw["ev"] = ev
        _TLBUF.append(kw)


def _tl_flush():
    if _TL_ON and _TLBUF:
        try:   # measurement only: a missing/full timeline directory must never stop the engine
            with open(os.path.join(TLDIR, "tl_%d.jsonl" % os.getpid()), "a") as f:
                for e in _TLBUF:
                    f.write(json.dumps(e) + "\n")
        except OSError:
            pass
        del _TLBUF[:]


# --------------------------------------------------------------------------- query hook (worker)
_QSTASH: dict[str, torch.Tensor] = {}
_QTLOG: list = []          # (layer, t_enter, t_exit) of Attention.forward calls (timing only)


def _install_query_hook():
    from vllm.model_executor.layers.attention.attention import Attention
    if getattr(Attention, "_quasar_qhook", False):
        return
    orig = Attention.forward

    def forward(self, query, key, value, *args, **kwargs):
        _QSTASH[self.layer_name] = (query, key, value)
        t_in = time.perf_counter()
        w_in = time.time()
        out = orig(self, query, key, value, *args, **kwargs)   # includes the connector's wait_for_layer_load
        if len(_QTLOG) < 4096:
            _QTLOG.append((self.layer_name, round(t_in, 4), round(time.perf_counter(), 4)))
        if _TL_ON:
            _TLBUF.append({"ev": "attn", "L": _layer_idx(self.layer_name), "t": w_in, "t1": time.time(),
                           "nq": int(query.shape[0])})
        return out

    Attention.forward = forward
    Attention._quasar_qhook = True


def _layer_idx(name: str) -> int:
    m = re.search(r"layers\.(\d+)\.", name)
    return int(m.group(1)) if m else -1


def _bits(t: torch.Tensor) -> np.ndarray:
    return t.to(torch.bfloat16).contiguous().view(torch.int16).numpy().view(np.uint16)


def _bf16(a: np.ndarray) -> torch.Tensor:
    return torch.from_numpy(np.ascontiguousarray(a).view(np.int16)).view(torch.bfloat16)


class QuasarMPConnector(LMCacheMPConnector):
    def __init__(self, vllm_config, role, kv_cache_config=None):
        super().__init__(vllm_config, role, kv_cache_config)
        self._q_role = role
        self._q_block = vllm_config.cache_config.block_size
        assert self._q_block == PAGE_TOK, "QUASAR B' needs --block-size 64 (one block == one 16 KiB page per head)"
        # The select step overwrites the request's first B prefix blocks with the selected pages. With vLLM
        # prefix caching those blocks could be shared with (or later reused by) other requests.
        assert not vllm_config.cache_config.enable_prefix_caching, "QUASAR B' needs --no-enable-prefix-caching"
        if role == KVConnectorRole.SCHEDULER:
            self._q_reqs: dict[str, dict] = {}      # req_id -> quasar info (active)
            self._q_index = None
            try:
                with open(INDEX) as f:
                    self._q_index = json.load(f)
                _log("index loaded from %s: T=%d (P=%d), stored %s" % (
                    INDEX, self._q_index["T"], self._q_index["P"],
                    time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self._q_index.get("time", 0)))))
            except Exception:
                _log("no QUASAR index at %s" % INDEX)
        else:
            _install_query_hook()
            self._q_dev = None
            self._q_run = None
            self._q_md_done: set[int] = set()
            self._q_nl = vllm_config.model_config.hf_config.num_hidden_layers
        _log("init role=%s block=%d" % (role, self._q_block))

    # ======================================================================= scheduler side
    @staticmethod
    def _qparams(request) -> dict | None:
        p = getattr(request, "kv_transfer_params", None) or {}
        return p.get("quasar")

    def get_num_new_matched_tokens(self, request, num_computed_tokens):
        t0 = time.time()
        ret = self._q_gnnmt(request, num_computed_tokens)
        _tl("lookup", req=request.request_id, t0=t0, ret=[ret[0], bool(ret[1])], ncomp=int(num_computed_tokens))
        return ret

    def update_connector_output(self, connector_output):
        super().update_connector_output(connector_output)
        fr = getattr(connector_output, "finished_recving", None)
        fs = getattr(connector_output, "finished_sending", None)
        if fr or fs:
            _tl("conn_out", recv=sorted(fr or ()), send=sorted(fs or ()))
            _tl_flush()

    # ----------------------------------------------------------------------- tier-aware routing (route="auto")
    # The thesis flow: KV found in host DRAM (LMCache L1) is used as before; only a prefix found on the SSD goes
    # down the in-SSD selection path.  A route="auto" request is first looked up in L1 ONLY (LMCache lookup with
    # "lmcache.hint.l1_only", host/lmcache_patches/0001: the server then neither searches L2 nor starts an L2->L1
    # load).  Decision:
    #   LMCACHE_L1       L1 holds every full chunk of the stored prefix -> LMCache path (the L1 lookup result)
    #   LMCACHE_PARTIAL  L1 holds only part of it -> ordinary LMCache lookup (L1 + L2), mixed path not implemented
    #   QUASAR           L1 holds none of it and the prompt starts with the QUASAR index prefix -> in-SSD selection
    #   LMCACHE_NOMATCH  the prompt does not start with the stored QUASAR prefix -> ordinary LMCache lookup
    # Requests without "route" behave exactly as before (budget_pct alone = always QUASAR).
    ROUTE_LOG = os.path.join(STATE, "quasar_route.jsonl")

    def _lookup_request_configs(self, tracker, num_computed_tokens):
        rc = super()._lookup_request_configs(tracker, num_computed_tokens)
        st = getattr(self, "_q_auto", {}).get(tracker.request_id)
        if st is not None and st.get("probe"):
            rc["lmcache.hint.l1_only"] = True
        return rc

    def _q_route_note(self, request, st, h1, T, cover):
        st["decision_logged"] = True
        rec = {"t": time.time(), "req": request.request_id, "route": "auto", "decision": st["decision"],
               "l1_hit_tok": int(h1), "T": int(T), "cover": int(cover), "prompt_tok": len(request.prompt_token_ids)}
        _log("route=auto -> %s: req %s, L1 hit %d/%d tok (stored prefix T=%d, prompt %d tok)" % (
            st["decision"], request.request_id, h1, cover, T, rec["prompt_tok"]))
        _tl("route", **{k: v for k, v in rec.items() if k != "t"})
        try:
            with open(self.ROUTE_LOG, "a") as f:
                f.write(json.dumps(rec) + "\n")
        except OSError:
            pass

    def _q_route_auto(self, request, num_computed_tokens, qp):
        rid = request.request_id
        if not hasattr(self, "_q_auto"):
            self._q_auto = {}
        st = self._q_auto.get(rid)
        idx = self._q_index
        T = idx["T"] if idx else 0
        chunk = self.scheduler_adapter.lmcache_tokens_per_chunk
        cover = T // chunk * chunk
        if st is None:
            ids = list(request.prompt_token_ids)
            match = bool(idx) and T >= PAGE_TOK and len(ids) > T and ids[:T] == idx["ids"]
            st = self._q_auto[rid] = {"probe": match, "decision": None if match else "LMCACHE_NOMATCH"}
            if not match:
                self._q_route_note(request, st, 0, T, cover)
        if st["decision"] == "QUASAR":
            return max(0, T - num_computed_tokens), False
        if st["decision"] is not None:                        # LMCache path (L1, partial re-lookup, no match)
            return super().get_num_new_matched_tokens(request, num_computed_tokens)
        # probe: L1-only lookup (asynchronous; the scheduler polls until the result is in)
        ret = super().get_num_new_matched_tokens(request, num_computed_tokens)
        if ret[0] is None:
            return ret
        tracker = self.request_trackers[rid]
        h1 = tracker.num_lmcache_hit_tokens
        st["probe"] = False
        if h1 >= cover:
            st["decision"] = "LMCACHE_L1"
            self._q_route_note(request, st, h1, T, cover)
            return ret
        if h1 > 0:
            # Look the request up again, L1 + L2, as an ordinary LMCache request.  The L1-only lookup's read locks
            # [0, h1) are released with the next FREE (same pattern as LMCache's own APC-shrink re-lookup).
            st["decision"] = "LMCACHE_PARTIAL"
            self._q_route_note(request, st, h1, T, cover)
            self.scheduler_adapter.cleanup_lookup_result(rid)
            tracker.pending_free_ranges.append((0, h1))
            tracker.num_stored_tokens = 0
            tracker.num_lmcache_hit_tokens = 0
            tracker.unfull_chunk_boundaries.clear()
            tracker.lookup_started_at = None
            return None, True
        # nothing in L1: the prefix is on the SSD -> QUASAR.  The L1-only lookup locked nothing.
        st["decision"] = "QUASAR"
        self._q_route_note(request, st, h1, T, cover)
        self.scheduler_adapter.cleanup_lookup_result(rid)
        return self._q_select_setup(request, num_computed_tokens, qp)

    def _q_gnnmt(self, request, num_computed_tokens):
        qp = self._qparams(request)
        if qp and qp.get("route") == "auto":
            return self._q_route_auto(request, num_computed_tokens, qp)
        if qp and "budget_pct" in qp and self._q_index:
            idx = self._q_index
            T = idx["T"]
            ids = list(request.prompt_token_ids)
            if T >= PAGE_TOK and len(ids) > T and ids[:T] == idx["ids"]:
                return self._q_select_setup(request, num_computed_tokens, qp)
            _log("lookup %s: no QUASAR prefix match (prompt %d tok, index T=%d) -> baseline path" % (
                request.request_id, len(ids), T))
        return super().get_num_new_matched_tokens(request, num_computed_tokens)

    def _q_select_setup(self, request, num_computed_tokens, qp):
        """Admit a request to the in-SSD selection path (its prompt starts with the stored prefix)."""
        idx = self._q_index
        T = idx["T"]
        P = T // PAGE_TOK
        budget = float(qp.get("budget_pct", 20.0))       # thesis default 20% if a route="auto" request gives none
        B = max(1, min(P, int(math.ceil(P * budget / 100.0))))
        pages = None
        if qp.get("policy") == "fixed":
            # diagnostic baseline: a page list chosen by the client (e.g. an oracle that knows where the
            # answer is), read with plain NVMe reads like "recent"; separates selection from budget
            pages = sorted({int(p) for p in qp.get("pages", []) if 0 <= int(p) < P})[:P] or [0]
            B = len(pages)
        tracker = self._get_or_create_request_tracker(request)
        tracker.state = _lmc.LMCacheMPRequestState.BYPASS_LMCACHE   # no LMCache retrieve for this request
        self._q_reqs[request.request_id] = {
            "phase": "select", "T": T, "P": P, "B": B, "L_prev": idx["L"],
            "n_queries": int(qp.get("n_queries", 32)), "policy": qp.get("policy", "cakv"),
            "kbase": idx["kbase"], "vbase": idx["vbase"], "lstride": idx["lstride"], "req": request.request_id,
            "pages": pages,
        }
        _log("lookup %s: prefix match T=%d (P=%d) -> B=%d pages/head (%.0f%%), %s" % (
            request.request_id, T, P, B, budget, qp.get("policy", "cakv")))
        return max(0, T - num_computed_tokens), False

    def build_connector_meta(self, scheduler_output):
        t0 = time.time()
        meta = self._q_build_meta(scheduler_output)
        if _TL_ON:
            _tl("sched_step", t0=t0, sched=dict(scheduler_output.num_scheduled_tokens),
                lmc=[[getattr(m, "request_id", "?"), str(getattr(m, "direction", "?"))] for m in getattr(meta, "requests", [])],
                quasar=(getattr(meta, "quasar", None) or {}).get("phase"))
            _tl_flush()
        return meta

    def _q_build_meta(self, scheduler_output):
        meta = super().build_connector_meta(scheduler_output)
        q = None
        # store request (turn N-1): whole prompt computed in this step
        for nr in scheduler_output.scheduled_new_reqs:
            tracker = self.request_trackers.get(nr.req_id)
            if nr.req_id in self._q_reqs:
                continue
            req_params = getattr(self, "_q_pending_store", {}).get(nr.req_id)
            if req_params is None:
                continue
            L = req_params["L"]
            if nr.num_computed_tokens != 0:
                # the worker takes the pages from this step's K/V rows, so the step must start at token 0
                # (an LMCache hit on the store turn would leave the first pages out): skip the QUASAR store
                self._q_pending_store.pop(nr.req_id, None)
                _log("store %s skipped: %d prompt tokens already computed (needs a full prefill from token 0)"
                     % (nr.req_id, nr.num_computed_tokens))
                continue
            if nr.num_computed_tokens + scheduler_output.num_scheduled_tokens[nr.req_id] >= L:
                q = dict(req_params, phase="store")
                self._q_reqs[nr.req_id] = q
                # the SSD region is about to be overwritten: the old index is invalid from now on
                # (if this request does not finish, no stale index points at half-written pages)
                self._q_index = None
                try:
                    os.remove(INDEX)
                except OSError:
                    pass
        # select / decode for an active QUASAR request
        for rid, info in self._q_reqs.items():
            if rid in scheduler_output.num_scheduled_tokens and info["phase"] in ("select", "decode"):
                q = dict(info)
                info["phase"] = "decode"          # next steps of this request are decode steps
        if q is not None:
            meta.quasar = q
            # this request's blocks are not the baseline layout any more: no LMCache store for it
            if q["phase"] in ("select", "decode"):
                meta.requests = [m for m in meta.requests if m.request_id != q["req"]]
                tr = self.request_trackers.get(q["req"])
                if tr is not None:
                    tr.store_scheduled = False
        return meta

    def update_state_after_alloc(self, request, blocks, num_external_tokens):
        _tl("alloc", req=request.request_id, n_ext=int(num_external_tokens))
        super().update_state_after_alloc(request, blocks, num_external_tokens)
        qp = self._qparams(request)
        if qp and qp.get("store"):
            L = len(request.prompt_token_ids)
            T = (L - 1) // PAGE_TOK * PAGE_TOK          # full pages only; the last token's page is left out
            if T < PAGE_TOK or T // PAGE_TOK > PMAX:
                _log("store %s skipped: prompt %d tok gives %d pages (need 1..%d)" % (
                    request.request_id, L, T // PAGE_TOK, PMAX))
                return
            if not hasattr(self, "_q_pending_store"):
                self._q_pending_store = {}
            self._q_pending_store[request.request_id] = {
                "req": request.request_id, "L": L, "T": T, "P": T // PAGE_TOK, "kbase": KBASE, "vbase": VBASE,
                "lstride": 0,  # not used: the worker and the index both use H * PMAX * 4 LBAs per layer
                "ids": list(request.prompt_token_ids[:T]),
            }

    def request_finished(self, request, block_ids):
        rid = request.request_id
        _tl("req_finished", req=rid)
        _tl_flush()
        info = self._q_reqs.pop(rid, None)
        ps = getattr(self, "_q_pending_store", {}).pop(rid, None)
        getattr(self, "_q_auto", {}).pop(rid, None)
        if info is not None and info["phase"] == "store":
            H = self._kv_heads()
            self._q_index = {"T": info["T"], "L": info["L"], "P": info["P"], "ids": info["ids"],
                             "kbase": KBASE, "vbase": VBASE, "lstride": H * PMAX * 4, "time": time.time()}
            with open(INDEX + ".tmp", "w") as f:
                json.dump(self._q_index, f)
            os.replace(INDEX + ".tmp", INDEX)
            _log("stored prefix of %s: T=%d (P=%d) -> index" % (rid, info["T"], info["P"]))
        return super().request_finished(request, block_ids)

    def _kv_heads(self) -> int:
        return self._vllm_config.model_config.get_num_kv_heads(self._vllm_config.parallel_config)

    # ======================================================================= worker side
    def _dev(self):
        if self._q_dev is None:
            sys.path.insert(0, os.environ.get("QUASAR_DIR", "/quasar"))
            import quasar_host as qh
            import cakv_ref as ref
            self._q_ref = ref
            self._q_dev = qh.Cosmos(qh.find_cosmos(None, False))
            _log("worker opened %s (%s)" % (self._q_dev.dev, qh.sysfs_model(self._q_dev.dev)))
        return self._q_dev

    def _q_meta(self):
        try:
            return getattr(self._get_connector_metadata(), "quasar", None)
        except Exception:
            return None

    def start_load_kv(self, forward_context, **kwargs):
        t0 = time.time()
        super().start_load_kv(forward_context, **kwargs)
        if _TL_ON:
            md = self._get_connector_metadata()
            reqs = [m.request_id for m in getattr(md, "requests", []) if str(getattr(m, "direction", "")) == "RETRIEVE"]
            _tl("start_load", t0=t0, retrieve=reqs, quasar=(getattr(md, "quasar", None) or {}).get("phase"))

    def get_finished(self, finished_req_ids):
        t0 = time.time()
        val = super().get_finished(finished_req_ids)
        if _TL_ON and (val[0] or val[1]):
            _tl("get_finished", t0=t0, send=sorted(val[0] or ()), recv=sorted(val[1] or ()))
            _tl_flush()
        return val

    def wait_for_save(self):
        t0 = time.time()
        super().wait_for_save()
        if _TL_ON:
            _tl("wait_for_save", t0=t0, save_s=round(getattr(self, "_q_save_acc", 0.0), 6))
            self._q_save_acc = 0.0
            _tl_flush()

    def save_kv_layer(self, layer_name, kv_layer, attn_metadata, **kwargs):
        ts = time.perf_counter()
        super().save_kv_layer(layer_name, kv_layer, attn_metadata, **kwargs)
        if _TL_ON:
            self._q_save_acc = getattr(self, "_q_save_acc", 0.0) + time.perf_counter() - ts
        q = self._q_meta()
        if not q or q["phase"] != "store":
            return
        dev = self._dev()
        ref = self._q_ref
        L = _layer_idx(layer_name)
        nb, H, bs, D2 = kv_layer.shape
        D = D2 // 2
        P, T = q["P"], q["T"]
        lstride = H * PMAX * 4
        # The CPU kernel keeps K/V in an ISA-specific packed block layout, so the pages are taken from
        # this layer's post-RoPE K/V rows of the step (the whole prompt from token 0 in one step).
        qsl = attn_metadata.query_start_loc
        if int(qsl[1] - qsl[0]) != int(attn_metadata.seq_lens[0]):
            raise RuntimeError("QUASAR store needs the whole prompt computed from token 0 in one step")
        _, key, value = _QSTASH[layer_name]
        t0 = time.perf_counter()
        K = key.view(-1, H, D)[:T].permute(1, 0, 2).contiguous()    # [H, T, 128] == [H][P][64][128]
        V = value.view(-1, H, D)[:T].permute(1, 0, 2).contiguous()
        dev.write(q["kbase"] + L * lstride, _bits(K).tobytes())
        dev.write(q["vbase"] + L * lstride, _bits(V).tobytes())
        self._q_record(q, L, {"L": L, "write_s": round(time.perf_counter() - t0, 4), "bytes": 2 * H * P * ref.PAGE_BYTES})

    def wait_for_layer_load(self, layer_name):
        super().wait_for_layer_load(layer_name)
        q = self._q_meta()
        if not q or q["phase"] not in ("select", "decode"):
            return
        from vllm.model_executor.layers.attention.attention import get_attention_context
        md, layer, kv_cache, _ = get_attention_context(layer_name)
        if md is None:
            return
        if md.seq_lens.numel() != 1:
            raise RuntimeError("QUASAR B' prototype supports one request per step (--max-num-seqs 1)")
        L = _layer_idx(layer_name)
        T, B = q["T"], q["B"]
        if q["phase"] == "select":
            w0 = time.time()
            info = self._q_select_and_fill(q, L, layer_name, layer, kv_cache, md)
            if _TL_ON:
                _tl("q_sel", t0=w0, **{k: info[k] for k in info if k not in ("sel", "t_in", "t_out")})
            self._q_record(q, L, info)
        self._q_compact(md, layer, T, B)

    def _q_select_and_fill(self, q, L, layer_name, layer, kv_cache, md):
        dev = self._dev()
        ref = self._q_ref
        T, P, B = q["T"], q["P"], q["B"]
        nb, H, bs, D2 = kv_cache.shape
        D = D2 // 2
        G = layer.impl.num_heads // H
        kb, vb = q["kbase"] + L * q["lstride"], q["vbase"] + L * q["lstride"]
        row = md.block_table[0].long()
        t0 = time.perf_counter()
        info = {"L": L, "B": B, "policy": q["policy"]}
        if q["policy"] == "cakv":
            query = _QSTASH[layer_name][0].view(-1, layer.impl.num_heads, D)   # this step's rows = prompt[T:]
            rows = query[max(0, q["L_prev"] - T):]                          # new-turn tokens only
            if rows.shape[0] == 0:
                # new prompt is not longer than the stored turn (e.g. the end was edited): use every row of
                # the step instead of sending R = 0 (rejected by the firmware as BAD_PARAM)
                rows = query
            n = rows.shape[0]
            nq = max(1, min(q["n_queries"], n))
            idx = np.unique(np.linspace(0, n - 1, nq).round().astype(int))
            qs = rows[idx]                                                  # [n, Hq, D]
            Q = qs.view(len(idx), H, G, D).permute(1, 2, 0, 3).reshape(H, G * len(idx), D)
            qb = _bits(Q)
            qbytes = ref.query_bytes(qb)
            h0 = time.perf_counter()
            dev.act_write(0, qbytes)
            h1 = time.perf_counter()
            cmd = ref.CakvCmd(q_off=0, out_off=0, k_lba=kb, v_lba=vb, T=T, H=H, R=qb.shape[1], B=B, pool=7)
            dev.cakv(cmd)
            h2 = time.perf_counter()
            hs = dev.act_read(0, 0x2000)
            h3 = time.perf_counter()
            hdr = ref.parse_header(hs)
            if hdr["magic"] != ref.CAKV_MAGIC or hdr["status"] != 0:
                raise RuntimeError("CaKV failed at layer %d: %s" % (L, hdr))
            if (hdr["T"], hdr["H"], hdr["R"], hdr["B"]) != (T, H, int(qb.shape[1]), B):
                # the firmware clips B to P; a mismatch means the K/V read below would be misaligned
                raise RuntimeError("CaKV header mismatch at layer %d: T/H/R/B %s vs sent %s" % (
                    L, (hdr["T"], hdr["H"], hdr["R"], hdr["B"]), (T, H, int(qb.shape[1]), B)))
            sel = np.frombuffer(hs, dtype="<u2", count=H * B, offset=ref.OUT_SEL_OFF).reshape(H, B).astype(np.int64)
            kv = dev.act_read(ref.OUT_KV_OFF, 2 * H * B * ref.PAGE_BYTES)
            h4 = time.perf_counter()
            # host-side split of ssd_s (seconds): query prep, 0x81 query write, 0x84 CaKV command round trip,
            # 0x82 header read, 0x82 selected K/V read
            info.update(h_qprep_s=round(h0 - t0, 6), h_qwrite_s=round(h1 - h0, 6), h_cmd_s=round(h2 - h1, 6),
                        h_hdr_s=round(h3 - h2, 6), h_kvread_s=round(h4 - h3, 6),
                        q_bytes=len(qbytes), kv_bytes=len(kv))
            arr = np.frombuffer(kv, dtype="<u2").reshape(2, H, B, PAGE_TOK, D)
            Kp, Vp = arr[0], arr[1]
            if os.environ.get("QUASAR_DEBUG") and L in (0, 14):
                np.savez(os.path.join(STATE, "dbg_bp_L%d.npz" % L), all_rows=_bits(query), idx=idx, qb=qb, sel=sel,
                         scores=np.frombuffer(dev.act_read(ref.OUT_SCORE_OFF, H * P * 4), "<f4").reshape(H, P),
                         T=T, L_prev=q["L_prev"], kb=kb, block_row=row[:P + 2].numpy())
            for k in ("us_kread", "us_logit", "us_softmax_pool", "us_topk", "us_vread", "us_gather", "us_total",
                      "nand_reads", "dram_hits"):
                info[k] = hdr[k]
            info["R"] = int(qb.shape[1])
        else:  # "recent" baseline: page 0 + most recent pages; "fixed": the client's page list; plain NVMe reads
            if q["policy"] == "fixed":
                pages = list(q["pages"])
            else:
                pages = sorted(set([0] + list(range(max(1, P - (B - 1)), P))))[:B]
            sel = np.tile(np.array(pages, dtype=np.int64), (H, 1))
            Kp = np.zeros((H, B, PAGE_TOK, D), np.uint16)
            Vp = np.zeros_like(Kp)
            for h in range(H):
                for j, p in enumerate(pages):
                    Kp[h, j] = np.frombuffer(dev.read(kb + (h * P + p) * 4, ref.PAGE_BYTES), "<u2").reshape(PAGE_TOK, D)
                    Vp[h, j] = np.frombuffer(dev.read(vb + (h * P + p) * 4, ref.PAGE_BYTES), "<u2").reshape(PAGE_TOK, D)
        t1 = time.perf_counter()
        # selected page j of head h -> slot (block row[j], offset i) of head h; K keeps its original RoPE.
        # Written with vLLM's own cache-update op, so the kernel's packed block layout is respected.
        kvirt = _bf16(Kp).permute(1, 2, 0, 3).reshape(B * PAGE_TOK, H, D).contiguous()   # [B*64, H, D]
        vvirt = _bf16(Vp).permute(1, 2, 0, 3).reshape(B * PAGE_TOK, H, D).contiguous()
        slots = (row[:B, None] * bs + torch.arange(PAGE_TOK)[None, :]).reshape(-1).to(md.slot_mapping.dtype)
        layer.impl.do_kv_cache_update(layer, kvirt, vvirt, kv_cache, slots)
        info["ssd_s"] = round(t1 - t0, 4)
        info["fill_s"] = round(time.perf_counter() - t1, 4)
        info["t_in"], info["t_out"] = round(t0, 4), round(time.perf_counter(), 4)   # gaps between layers = model compute
        info["sel"] = sel.tolist()
        return info

    def _q_compact(self, md, layer, T, B):
        """Shorten this step's attention metadata to [B selected blocks | blocks from token T on]."""
        if getattr(md, "_quasar_done", False):     # metadata object may be shared by all layers
            return
        from vllm import _cpu_ops as ops
        from vllm import envs
        bs = self._q_block
        seq = int(md.seq_lens[0])
        row = md.block_table[0]
        tail = (seq - T + bs - 1) // bs
        new_row = torch.cat([row[:B], row[T // bs:T // bs + tail]])
        bt = md.block_table.clone()
        bt[0, :new_row.numel()] = new_row
        sl = md.seq_lens.clone()
        sl[0] = seq - T + B * bs
        md.block_table = bt
        md.seq_lens = sl
        md.max_seq_len = int(sl[0])
        md.scheduler_metadata = ops.cpu_attn_get_scheduler_metadata(
            num_reqs=1, num_heads=layer.impl.num_heads, num_kv_heads=layer.impl.num_kv_heads,
            head_dim=layer.impl.head_size, seq_lens=sl, dtype=self._vllm_config.model_config.dtype,
            query_start_loc=md.query_start_loc, causal=md.causal, sliding_window_size=-1, isa=layer.isa,
            enable_kv_split=envs.VLLM_CPU_ATTN_SPLIT_KV, dynamic_causal=md.dynamic_causal,
            kv_cache_dtype=layer.impl.kv_cache_dtype)
        md._quasar_done = True

    def _q_record(self, q, L, info):
        if self._q_run is None or self._q_run.get("req") != q["req"] or self._q_run.get("phase") != q["phase"]:
            self._q_run = {"req": q["req"], "phase": q["phase"], "T": q.get("T"), "P": q.get("P"), "B": q.get("B"),
                           "t0": time.time(), "layers": []}
            # attention-call timing of this run only. Entries are appended when a forward returns, so the
            # list holds L0..L(n-2) of this step when it is saved at the last layer (that layer's own call
            # is still running). The previous version kept one stale entry of the step before.
            del _QTLOG[:]
        self._q_run["layers"].append(info)
        if L == self._q_nl - 1:
            self._q_run["wall_s"] = round(time.time() - self._q_run["t0"], 3)
            self._q_run["attn_calls"] = list(_QTLOG)
            with open(LASTRUN + ".tmp", "w") as f:
                json.dump(self._q_run, f)
            os.replace(LASTRUN + ".tmp", LASTRUN)
            _log("%s %s done: %d layers, %.2f s" % (q["phase"], q["req"], len(self._q_run["layers"]), self._q_run["wall_s"]))
            self._q_run = None
