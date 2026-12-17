"""CaKV reference model and on-flash / on-wire formats for the OpenQUASAR FPGA prototype.

This file is the specification of what firmware `AISSDFTL/src/gemm/cakv.c` computes.
`select_exact()` reproduces the firmware bit-for-bit: same float32 operations in the
same order. `select_fp64()` is the plain float64 algorithm (paper Fig. 4b), used to
measure the error introduced by float32/exp approximation (it should be ~zero).

CaKV (paper Sec. IV-B), for each KV head h:
    A_g      = softmax(Q_{S,g} K_pre,h^T / sqrt(d_head))      softmax over prefix tokens t
    w_h(t)   = mean_{i in S, g in G_h} A_g(i, t)
    m_h      = MaxPool(w_h; k=7)                              stride 1, window [t-3, t+3], clipped
    s_h(P)   = mean_{t in P} m_h(t)                           64-token pages; last page: valid tokens only
    P*_h     = Top(P, s_h; B pages)                           ties -> lower page index; output sorted ascending

Fixed by this prototype: d_head = 128, 64 tokens/page, bf16 K/V/Q.
One 64-token page of one head = 64 * 128 * 2 B = 16 KiB = one Cosmos+ FTL slice = 4 LBAs.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

import numpy as np

D_HEAD = 128
PAGE_TOKENS = 64
PAGE_BYTES = PAGE_TOKENS * D_HEAD * 2          # 16384
LBAS_PER_PAGE = 4                               # 4 KiB LBA, 16 KiB slice
OPC_CAKV = 0x84                                 # vendor I/O, no data transfer (bits[1:0]=00)
OPC_ACT_WRITE = 0x81                            # host -> IFMAP DRAM
OPC_ACT_READ = 0x82                             # OFMAP DRAM -> host

# Output layout in OFMAP (offsets relative to the CDW3 output offset)
OUT_HDR_OFF = 0x00000
OUT_SEL_OFF = 0x00100      # uint16 [H][B]
OUT_SCORE_OFF = 0x02000    # float32 [H][P]
OUT_KV_OFF = 0x10000       # selected K pages [H][B][16 KiB], then selected V pages
OUT_REGION_BYTES = 0x01000000   # OFMAP region is 16 MiB
CAKV_MAGIC = 0x564B4143    # 'CAKV'

HDR_FIELDS = [
    "magic", "version", "status", "T", "H", "R", "P", "B", "pool", "flags",
    "tick_hz", "us_kread", "us_logit", "us_softmax_pool", "us_topk", "us_vread",
    "us_gather", "us_total", "nand_reads", "dram_hits", "k_lba", "v_lba",
    "sel_off", "score_off", "k_off", "v_off", "bytes_total",
]
STATUS = {0: "OK", 1: "BAD_PARAM", 2: "UNMAPPED_SLICE", 3: "NO_MEMORY", 4: "NAND_FAIL", 5: "TEP_BUSY"}

F32 = np.float32
SCALE = F32(1.0 / np.sqrt(D_HEAD))   # 0.088388346f
EXP_CUTOFF = F32(-60.0)              # exp(x) := 0 for x < -60 (keeps all values normal; no denormals)
LOG2E = F32(1.4426950408889634)
LN2_HI = F32(0.693145751953125)
LN2_LO = F32(1.4286067653e-06)
EXP_C = [F32(1.0), F32(1.0), F32(0.5), F32(1.0 / 6), F32(1.0 / 24), F32(1.0 / 120), F32(1.0 / 720)]


# ---------------------------------------------------------------- bf16 helpers
def f32_to_bf16(x: np.ndarray) -> np.ndarray:
    """Round-to-nearest-even float32 -> bf16 bits (uint16)."""
    u = np.ascontiguousarray(x, dtype=np.float32).view(np.uint32)
    rounding = ((u >> 16) & 1) + np.uint32(0x7FFF)
    return ((u + rounding) >> 16).astype(np.uint16)


def bf16_to_f32(b: np.ndarray) -> np.ndarray:
    return (np.asarray(b, dtype=np.uint16).astype(np.uint32) << 16).view(np.float32)


def num_pages(T: int) -> int:
    return (T + PAGE_TOKENS - 1) // PAGE_TOKENS


# ---------------------------------------------------------------- deterministic float32 exp (mirrors cakv_expf in C)
def exp_det(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=np.float32)
    out = np.zeros_like(x)
    ok = ~(x < EXP_CUTOFF)
    xv = x[ok]
    t = (xv * LOG2E).astype(F32)
    t = (t + F32(0.5)).astype(F32)
    n = t.astype(np.int32)                         # C: (int)t truncates toward zero
    n = n - ((n.astype(F32) > t).astype(np.int32))  # floor
    nf = n.astype(F32)
    r = (xv - (nf * LN2_HI).astype(F32)).astype(F32)
    r = (r - (nf * LN2_LO).astype(F32)).astype(F32)
    p = EXP_C[6]
    for c in (EXP_C[5], EXP_C[4], EXP_C[3], EXP_C[2], EXP_C[1], EXP_C[0]):
        p = ((p * r).astype(F32) + c).astype(F32)
    scale = ((n + 127).astype(np.uint32) << 23).view(np.float32)
    out[ok] = (p * scale).astype(F32)
    return out


# ---------------------------------------------------------------- exact (firmware-identical) CaKV
def select_exact(K_bf16: np.ndarray, Q_bf16: np.ndarray, B: int, pool: int = 7):
    """K_bf16: uint16 [H, T, 128]; Q_bf16: uint16 [H, R, 128] (rows r = g*S + i, post-RoPE).

    Returns dict with float32 page scores [H, P], selected pages [H, B] (sorted), and intermediates.
    Every float32 op mirrors cakv.c; reductions are sequential in the same index order.
    """
    H, T, D = K_bf16.shape
    assert D == D_HEAD and Q_bf16.shape[0] == H and Q_bf16.shape[2] == D_HEAD
    R = Q_bf16.shape[1]
    P = num_pages(T)
    B = min(B, P)
    half = pool // 2
    scores = np.zeros((H, P), dtype=F32)
    sel = np.zeros((H, B), dtype=np.uint16)
    w_all = np.zeros((H, T), dtype=F32)
    for h in range(H):
        k = bf16_to_f32(K_bf16[h])          # [T, D]
        q = bf16_to_f32(Q_bf16[h])          # [R, D]
        # logits: acc = 0; for d in 0..127: acc = acc + q[r,d]*k[t,d]   (product exact for bf16 inputs)
        acc = np.zeros((R, T), dtype=F32)
        for d in range(D):
            acc = (acc + (q[:, d:d + 1] * k[None, :, d]).astype(F32)).astype(F32)
        L = (acc * SCALE).astype(F32)
        # softmax per row, then w[t] += A[r,t] in r order
        w = np.zeros(T, dtype=F32)
        for r in range(R):
            m = L[r].max()
            e = exp_det((L[r] - m).astype(F32))
            s = F32(0.0)
            for v in e:                      # sequential sum over t (C does the same loop)
                s = F32(s + v)
            w = (w + (e / s).astype(F32)).astype(F32)
        w = (w / F32(R)).astype(F32)
        w_all[h] = w
        # max-pool, window [t-half, t+half] clipped
        mp = np.empty(T, dtype=F32)
        for t in range(T):
            mp[t] = w[max(0, t - half):min(T, t + half + 1)].max()
        # page mean (sequential sum)
        for p in range(P):
            seg = mp[p * PAGE_TOKENS:min(T, (p + 1) * PAGE_TOKENS)]
            s = F32(0.0)
            for v in seg:
                s = F32(s + v)
            scores[h, p] = F32(s / F32(len(seg)))
        # top-B: score desc, then page index asc
        order = sorted(range(P), key=lambda p: (-float(scores[h, p]), p))[:B]
        sel[h] = np.array(sorted(order), dtype=np.uint16)
    return {"scores": scores, "sel": sel, "w": w_all, "P": P, "B": B}


def select_fp64(K_bf16: np.ndarray, Q_bf16: np.ndarray, B: int, pool: int = 7):
    """Plain float64 CaKV (algorithm reference, no firmware emulation)."""
    H, T, _ = K_bf16.shape
    P = num_pages(T)
    B = min(B, P)
    half = pool // 2
    scores = np.zeros((H, P))
    sel = np.zeros((H, B), dtype=np.uint16)
    for h in range(H):
        k = bf16_to_f32(K_bf16[h]).astype(np.float64)
        q = bf16_to_f32(Q_bf16[h]).astype(np.float64)
        L = q @ k.T / np.sqrt(D_HEAD)
        L -= L.max(axis=1, keepdims=True)
        A = np.exp(L)
        A /= A.sum(axis=1, keepdims=True)
        w = A.mean(axis=0)
        mp = np.array([w[max(0, t - half):min(T, t + half + 1)].max() for t in range(T)])
        for p in range(P):
            scores[h, p] = mp[p * PAGE_TOKENS:(p + 1) * PAGE_TOKENS].mean()
        order = sorted(range(P), key=lambda p: (-scores[h, p], p))[:B]
        sel[h] = np.array(sorted(order), dtype=np.uint16)
    return {"scores": scores, "sel": sel, "P": P, "B": B}


# ---------------------------------------------------------------- formats
def kv_to_pages(X_bf16: np.ndarray) -> bytes:
    """[H, T, 128] bf16 -> flash image [H][P][64][128] bf16 little-endian, last page zero-padded."""
    H, T, D = X_bf16.shape
    P = num_pages(T)
    buf = np.zeros((H, P * PAGE_TOKENS, D), dtype=np.uint16)
    buf[:, :T] = X_bf16
    return buf.astype("<u2").tobytes()


def page_bytes(X_bf16: np.ndarray, h: int, p: int) -> bytes:
    H, T, D = X_bf16.shape
    pg = np.zeros((PAGE_TOKENS, D), dtype=np.uint16)
    seg = X_bf16[h, p * PAGE_TOKENS:min(T, (p + 1) * PAGE_TOKENS)]
    pg[:len(seg)] = seg
    return pg.astype("<u2").tobytes()


def query_bytes(Q_bf16: np.ndarray) -> bytes:
    """[H, R, 128] bf16 -> IFMAP image (row-major, little-endian)."""
    return np.ascontiguousarray(Q_bf16, dtype=np.uint16).astype("<u2").tobytes()


@dataclass
class CakvCmd:
    q_off: int          # CDW2: byte offset of queries in IFMAP
    out_off: int        # CDW3: byte offset of output in OFMAP
    k_lba: int          # CDW10 (multiple of 4)
    v_lba: int          # CDW11 (multiple of 4)
    T: int              # CDW12
    H: int              # CDW13[7:0]
    R: int              # CDW13[31:16]
    B: int              # CDW14
    pool: int = 7       # CDW15[7:0]
    flags: int = 0      # CDW15[15:8]: bit0 = do not return V, bit1 = do not return K

    def cdws(self) -> dict:
        return {
            "cdw2": self.q_off, "cdw3": self.out_off, "cdw10": self.k_lba, "cdw11": self.v_lba,
            "cdw12": self.T, "cdw13": (self.H & 0xFF) | ((self.R & 0xFFFF) << 16),
            "cdw14": self.B, "cdw15": (self.pool & 0xFF) | ((self.flags & 0xFF) << 8),
        }

    def output_bytes(self) -> int:
        P = num_pages(self.T)
        B = min(self.B, P)
        n = OUT_KV_OFF
        if not (self.flags & 2):
            n += self.H * B * PAGE_BYTES
        if not (self.flags & 1):
            n += self.H * B * PAGE_BYTES
        return n


def parse_header(buf: bytes) -> dict:
    vals = struct.unpack_from("<%dI" % len(HDR_FIELDS), buf, OUT_HDR_OFF)
    hdr = dict(zip(HDR_FIELDS, vals))
    hdr["status_name"] = STATUS.get(hdr["status"], "?")
    return hdr


def parse_output(buf: bytes) -> dict:
    hdr = parse_header(buf)
    H, P, B = hdr["H"], hdr["P"], hdr["B"]
    sel = np.frombuffer(buf, dtype="<u2", count=H * B, offset=OUT_SEL_OFF).reshape(H, B)
    scores = np.frombuffer(buf, dtype="<f4", count=H * P, offset=OUT_SCORE_OFF).reshape(H, P)
    out = {"hdr": hdr, "sel": sel, "scores": scores}
    off = OUT_KV_OFF
    if not (hdr["flags"] & 2):
        out["K"] = np.frombuffer(buf, dtype="<u2", count=H * B * PAGE_TOKENS * D_HEAD, offset=off).reshape(H, B, PAGE_TOKENS, D_HEAD)
        off += H * B * PAGE_BYTES
    if not (hdr["flags"] & 1):
        out["V"] = np.frombuffer(buf, dtype="<u2", count=H * B * PAGE_TOKENS * D_HEAD, offset=off).reshape(H, B, PAGE_TOKENS, D_HEAD)
    return out


def expected_pages(X_bf16: np.ndarray, sel: np.ndarray) -> np.ndarray:
    """Gather the expected selected pages [H, B, 64, 128] from the source tensor."""
    H, B = sel.shape
    out = np.zeros((H, B, PAGE_TOKENS, D_HEAD), dtype=np.uint16)
    for h in range(H):
        for j, p in enumerate(sel[h]):
            out[h, j] = np.frombuffer(page_bytes(X_bf16, h, int(p)), dtype="<u2").reshape(PAGE_TOKENS, D_HEAD)
    return out
