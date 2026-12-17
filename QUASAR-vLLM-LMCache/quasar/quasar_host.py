#!/usr/bin/env python3
"""OpenQUASAR host tool (Linux experiment PC): drive the CaKV command on the Cosmos+ board.

Needs: python3, numpy, root (NVMe passthrough ioctl). No GPU, no nvme-cli required.

  sudo python3 quasar_host.py info
  sudo python3 quasar_host.py selftest                      # synthetic data, end-to-end check
  sudo python3 quasar_host.py run --case cases/qwen_L14      # real-model case made by gen_case.py
       [--evict]          flush the SSD write-back buffer first so K/V are read from NAND
       [--k-lba N] [--v-lba M] [--budget-pct 20]

Each run writes <out>/result.json (all checks, timings, traffic) and <out>/cakv_out.bin (raw output).
Safety: refuses any device whose model string does not contain "Cosmos" (override: --dev, --i-know).
"""
from __future__ import annotations

import argparse
import ctypes
import glob
import json
import mmap
import os
import re
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cakv_ref as ref  # noqa: E402

NVME_IOCTL_IO_CMD = 0xC0484E43
LBA_BYTES = 4096
ACT_CHUNK = 4096          # firmware limit for 0x81 / 0x82 per command
RW_CHUNK = 256 * 1024     # <= MDTS (1 MiB)
DEFAULT_K_LBA = 0x00100000            # 4 GiB into the device
DEFAULT_V_LBA = 0x00180000            # 6 GiB
DEFAULT_EVICT_LBA = 0x00200000        # 8 GiB, filler for write-buffer eviction
EVICT_BYTES = 16 * 1024 * 1024        # > 4 MiB write-back buffer (256 x 16 KiB)


class PassthruCmd(ctypes.Structure):
    _fields_ = [
        ("opcode", ctypes.c_uint8), ("flags", ctypes.c_uint8), ("rsvd1", ctypes.c_uint16),
        ("nsid", ctypes.c_uint32), ("cdw2", ctypes.c_uint32), ("cdw3", ctypes.c_uint32),
        ("metadata", ctypes.c_uint64), ("addr", ctypes.c_uint64),
        ("metadata_len", ctypes.c_uint32), ("data_len", ctypes.c_uint32),
        ("cdw10", ctypes.c_uint32), ("cdw11", ctypes.c_uint32), ("cdw12", ctypes.c_uint32),
        ("cdw13", ctypes.c_uint32), ("cdw14", ctypes.c_uint32), ("cdw15", ctypes.c_uint32),
        ("timeout_ms", ctypes.c_uint32), ("result", ctypes.c_uint32),
    ]


assert ctypes.sizeof(PassthruCmd) == 72


class NvmeError(RuntimeError):
    pass


class Cosmos:
    def __init__(self, dev: str, nsid: int = 1):
        self.dev = dev
        self.nsid = nsid
        self.fd = os.open(dev, os.O_RDWR)
        self.buf = mmap.mmap(-1, 1 << 20)        # page-aligned 1 MiB bounce buffer
        self.buf_addr = ctypes.addressof(ctypes.c_char.from_buffer(self.buf))
        self.stats = {"cmds": 0}

    def close(self):
        os.close(self.fd)

    def cmd(self, opcode, data_len=0, timeout_ms=60000, **cdw):
        c = PassthruCmd()
        c.opcode = opcode
        c.nsid = self.nsid
        c.addr = self.buf_addr if data_len else 0
        c.data_len = data_len
        c.timeout_ms = timeout_ms
        for k, v in cdw.items():
            setattr(c, k, v & 0xFFFFFFFF)
        import fcntl
        rc = fcntl.ioctl(self.fd, NVME_IOCTL_IO_CMD, c)
        self.stats["cmds"] += 1
        if rc != 0:
            raise NvmeError("opcode 0x%02x failed: NVMe status 0x%x (SCT %d, SC 0x%02x)"
                            % (opcode, rc, (rc >> 8) & 7, rc & 0xFF))
        return c.result

    # -- standard NVM I/O
    def write(self, lba: int, data: bytes):
        assert len(data) % LBA_BYTES == 0
        for off in range(0, len(data), RW_CHUNK):
            chunk = data[off:off + RW_CHUNK]
            self.buf[:len(chunk)] = chunk
            slba = lba + off // LBA_BYTES
            self.cmd(0x01, len(chunk), cdw10=slba, cdw11=slba >> 32, cdw12=len(chunk) // LBA_BYTES - 1)

    def read(self, lba: int, nbytes: int) -> bytes:
        out = bytearray()
        for off in range(0, nbytes, RW_CHUNK):
            n = min(RW_CHUNK, nbytes - off)
            slba = lba + off // LBA_BYTES
            self.cmd(0x02, n, cdw10=slba, cdw11=slba >> 32, cdw12=n // LBA_BYTES - 1)
            out += self.buf[:n]
        return bytes(out)

    # -- OpenASTRA/OpenQUASAR vendor commands
    def act_write(self, off: int, data: bytes):
        for o in range(0, len(data), ACT_CHUNK):
            chunk = data[o:o + ACT_CHUNK]
            self.buf[:len(chunk)] = chunk
            self.cmd(ref.OPC_ACT_WRITE, len(chunk), cdw10=off + o, cdw12=len(chunk))

    def act_read(self, off: int, nbytes: int) -> bytes:
        out = bytearray()
        for o in range(0, nbytes, ACT_CHUNK):
            n = min(ACT_CHUNK, nbytes - o)
            self.cmd(ref.OPC_ACT_READ, n, cdw10=off + o, cdw12=n)
            out += self.buf[:n]
        return bytes(out)

    def cakv(self, c: ref.CakvCmd, timeout_ms=300000):
        return self.cmd(ref.OPC_CAKV, 0, timeout_ms=timeout_ms, **c.cdws())


# ---------------------------------------------------------------- device discovery
def find_cosmos(explicit: str | None, i_know: bool) -> str:
    if explicit:
        model = sysfs_model(explicit)
        if "cosmos" not in model.lower() and not i_know:
            sys.exit("refusing %s: model '%s' is not Cosmos+ (use --i-know to override)" % (explicit, model))
        return explicit
    found = [d for d in sorted(glob.glob("/dev/nvme[0-9]*n1")) if "cosmos" in sysfs_model(d).lower()]
    if not found:
        sys.exit("no NVMe namespace with model 'Cosmos' found. Did you boot the host after 'Turn on the host PC'? (lspci, nvme list)")
    return found[0]


def dev_capacity_bytes(dev: str) -> int:
    try:
        return int(open("/sys/block/%s/size" % os.path.basename(dev)).read()) * 512
    except OSError:
        return 0


def sysfs_model(dev: str) -> str:
    m = re.match(r"(nvme\d+)", os.path.basename(dev))
    ctrl = m.group(1) if m else "?"
    for p in ("/sys/class/nvme/%s/model" % ctrl, "/sys/block/%s/device/model" % os.path.basename(dev)):
        try:
            return open(p).read().strip()
        except OSError:
            pass
    return "?"


# ---------------------------------------------------------------- end-to-end run
def run_case(dev: Cosmos, K, V, Q, B, pool, k_lba, v_lba, evict, out_dir, meta):
    H, T, _ = K.shape
    R = Q.shape[1]
    P = ref.num_pages(T)
    B = min(B, P)
    os.makedirs(out_dir, exist_ok=True)
    res = {"meta": meta, "T": T, "H": H, "R": R, "P": P, "B": B, "pool": pool,
           "k_lba": k_lba, "v_lba": v_lba, "device": dev.dev, "timings_host_s": {}}
    th = res["timings_host_s"]
    kv_bytes = H * P * ref.PAGE_BYTES
    cap = dev_capacity_bytes(dev.dev)
    assert k_lba % 4 == 0 and v_lba % 4 == 0, "K/V base LBA must be 16 KiB aligned"
    assert abs(k_lba - v_lba) * LBA_BYTES >= kv_bytes, "K and V regions overlap"
    hi = max(k_lba, v_lba) * LBA_BYTES + kv_bytes
    if evict:
        hi = max(hi, DEFAULT_EVICT_LBA * LBA_BYTES + EVICT_BYTES)
    if cap and hi > cap:
        sys.exit("LBA range ends at %.1f GiB > device capacity %.1f GiB; lower --k-lba/--v-lba" % (hi / 2**30, cap / 2**30))
    res["device_capacity_bytes"] = cap

    # 1) store prefix K/V in the SSD layout (one 16 KiB page = 64 tokens of one head)
    t0 = time.perf_counter()
    dev.write(k_lba, ref.kv_to_pages(K))
    dev.write(v_lba, ref.kv_to_pages(V))
    th["store_kv"] = time.perf_counter() - t0

    # 2) sanity: read back one K page with a standard NVMe read (before eviction: a read
    #    re-inserts the slice into the controller's data buffer)
    pg = dev.read(k_lba, ref.PAGE_BYTES)
    res["readback_page0_ok"] = pg == ref.page_bytes(K, 0, 0)

    if evict:
        t0 = time.perf_counter()
        filler = os.urandom(RW_CHUNK)
        for off in range(0, EVICT_BYTES, RW_CHUNK):
            dev.write(DEFAULT_EVICT_LBA + off // LBA_BYTES, filler)
        th["evict"] = time.perf_counter() - t0

    # 3) upload sampled queries to controller DRAM (IFMAP)
    t0 = time.perf_counter()
    qbytes = ref.query_bytes(Q)
    dev.act_write(0, qbytes)
    th["upload_q"] = time.perf_counter() - t0

    # 4) CaKV command: selection inside the SSD
    cmd = ref.CakvCmd(q_off=0, out_off=0, k_lba=k_lba, v_lba=v_lba, T=T, H=H, R=R, B=B, pool=pool)
    t0 = time.perf_counter()
    err = None
    try:
        dev.cakv(cmd)
    except NvmeError as e:
        err = str(e)
    th["cakv_cmd"] = time.perf_counter() - t0

    # 5) read back header + selection + selected K/V
    t0 = time.perf_counter()
    hdr_raw = dev.act_read(0, ref.OUT_KV_OFF)
    hdr = ref.parse_header(hdr_raw)
    total = hdr["bytes_total"] if (hdr["magic"] == ref.CAKV_MAGIC and hdr["status"] == 0) else ref.OUT_KV_OFF
    raw = hdr_raw + (dev.act_read(ref.OUT_KV_OFF, total - ref.OUT_KV_OFF) if total > ref.OUT_KV_OFF else b"")
    th["readback"] = time.perf_counter() - t0
    open(os.path.join(out_dir, "cakv_out.bin"), "wb").write(raw)
    res["hdr"] = hdr
    res["nvme_error"] = err
    if err or hdr["magic"] != ref.CAKV_MAGIC or hdr["status"] != 0:
        res["pass"] = False
        json.dump(res, open(os.path.join(out_dir, "result.json"), "w"), indent=2, default=str)
        print(json.dumps(res, indent=2, default=str))
        return res

    out = ref.parse_output(raw)

    # 6) checks against the reference (bit-exact) and the float64 algorithm
    t0 = time.perf_counter()
    ex = ref.select_exact(K, Q, B, pool)
    f64 = ref.select_fp64(K, Q, B, pool)
    th["reference_cpu"] = time.perf_counter() - t0
    chk = res["checks"] = {}
    chk["scores_bitexact"] = bool(np.array_equal(out["scores"].view(np.uint32), ex["scores"].view(np.uint32)))
    chk["scores_max_abs_diff"] = float(np.max(np.abs(out["scores"] - ex["scores"])))
    chk["sel_equal"] = bool(np.array_equal(out["sel"], ex["sel"]))
    chk["K_pages_bitexact"] = bool(np.array_equal(out["K"], ref.expected_pages(K, out["sel"])))
    chk["V_pages_bitexact"] = bool(np.array_equal(out["V"], ref.expected_pages(V, out["sel"])))
    chk["sel_overlap_vs_fp64"] = float(np.mean([len(set(a) & set(b)) / len(a)
                                                for a, b in zip(out["sel"].tolist(), f64["sel"].tolist())]))
    chk["read_from_nand"] = hdr["dram_hits"] == 0 and hdr["nand_reads"] == H * P + H * B
    if meta.get("needle_pages"):
        chk["needle_pages_selected_per_head"] = [sorted(set(meta["needle_pages"]) & set(s)) for s in out["sel"].tolist()]
    res["pass"] = all(chk[k] for k in ("scores_bitexact", "sel_equal", "K_pages_bitexact", "V_pages_bitexact"))

    # 7) traffic accounting [Analytical] for this layer: what would cross the SSD->host link
    full_kv = 2 * H * P * ref.PAGE_BYTES
    gpu_side = H * P * ref.PAGE_BYTES + H * B * ref.PAGE_BYTES
    quasar = 2 * H * B * ref.PAGE_BYTES
    res["traffic_bytes"] = {"full_kv": full_kv, "reselect_on_host(all K + sel V)": gpu_side,
                            "quasar(sel K + sel V)": quasar, "query_upload": len(qbytes),
                            "quasar_vs_full": quasar / full_kv}
    res["selected_pages"] = out["sel"].tolist()
    json.dump(res, open(os.path.join(out_dir, "result.json"), "w"), indent=2, default=str)
    print_summary(res)
    return res


def print_summary(res):
    h = res["hdr"]
    c = res["checks"]
    print("=" * 78)
    print(" OpenQUASAR CaKV on Cosmos+ FPGA   T=%d H=%d R=%d P=%d B=%d" % (res["T"], res["H"], res["R"], res["P"], res["B"]))
    print("-" * 78)
    print(" [Measured] FPGA result vs reference")
    print("   page scores bit-exact      : %s" % c["scores_bitexact"])
    print("   selected pages identical   : %s" % c["sel_equal"])
    print("   returned K pages bit-exact : %s" % c["K_pages_bitexact"])
    print("   returned V pages bit-exact : %s" % c["V_pages_bitexact"])
    print("   overlap vs float64 algo    : %.3f" % c["sel_overlap_vs_fp64"])
    if "needle_pages_selected_per_head" in c:
        print("   needle pages %s selected per KV head: %s" % (res["meta"]["needle_pages"], c["needle_pages_selected_per_head"]))
    print("   NAND page reads / wbuf hits: %d / %d  (all from NAND: %s)" % (h["nand_reads"], h["dram_hits"], c["read_from_nand"]))
    print(" [Measured] in-SSD time breakdown (ARM Cortex-A9 + 2-ch NAND, us)")
    for k in ("us_kread", "us_logit", "us_softmax_pool", "us_topk", "us_vread", "us_gather", "us_total"):
        print("   %-16s %10d" % (k[3:], h[k]))
    print(" [Measured] host side (s): " + ", ".join("%s %.3f" % kv for kv in res["timings_host_s"].items()))
    t = res["traffic_bytes"]
    print(" [Analytical] link traffic: full KV %.1f MiB | host-side reselect %.1f MiB | QUASAR %.1f MiB (%.0f%% of full)"
          % (t["full_kv"] / 2**20, t["reselect_on_host(all K + sel V)"] / 2**20, t["quasar(sel K + sel V)"] / 2**20,
             100 * t["quasar_vs_full"]))
    print("=" * 78)
    print(" PASS" if res["pass"] else " FAIL")


def load_case(d):
    meta = json.load(open(os.path.join(d, "meta.json")))
    K = np.load(os.path.join(d, "k.npy"))
    V = np.load(os.path.join(d, "v.npy"))
    Q = np.load(os.path.join(d, "q.npy"))
    return meta, K, V, Q


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["info", "selftest", "run"])
    ap.add_argument("--dev")
    ap.add_argument("--i-know", action="store_true")
    ap.add_argument("--case")
    ap.add_argument("--out")
    ap.add_argument("--k-lba", type=lambda s: int(s, 0), default=DEFAULT_K_LBA)
    ap.add_argument("--v-lba", type=lambda s: int(s, 0), default=DEFAULT_V_LBA)
    ap.add_argument("--budget-pct", type=float, default=20.0)
    ap.add_argument("--pool", type=int, default=7)
    ap.add_argument("--evict", action="store_true")
    ap.add_argument("--T", type=int, default=1024)
    ap.add_argument("--H", type=int, default=2)
    ap.add_argument("--R", type=int, default=32)
    a = ap.parse_args()

    dev = Cosmos(find_cosmos(a.dev, a.i_know))
    print("device:", dev.dev, "model:", sysfs_model(dev.dev))
    if a.action == "info":
        return

    if a.action == "selftest":
        rng = np.random.default_rng(7)
        K = ref.f32_to_bf16(rng.standard_normal((a.H, a.T, 128)).astype(np.float32))
        V = ref.f32_to_bf16(rng.standard_normal((a.H, a.T, 128)).astype(np.float32))
        Q = ref.f32_to_bf16(rng.standard_normal((a.H, a.R, 128)).astype(np.float32))
        meta = {"source": "synthetic", "seed": 7}
        out = a.out or "results/selftest_T%d_H%d_R%d" % (a.T, a.H, a.R)
    else:
        meta, K, V, Q = load_case(a.case)
        out = a.out or os.path.join("results", os.path.basename(os.path.normpath(a.case)))
    P = ref.num_pages(K.shape[1])
    B = max(1, int(np.ceil(P * a.budget_pct / 100.0)))
    res = run_case(dev, K, V, Q, B, a.pool, a.k_lba, a.v_lba, a.evict, out, meta)
    dev.close()
    sys.exit(0 if res.get("pass") else 1)


if __name__ == "__main__":
    main()
