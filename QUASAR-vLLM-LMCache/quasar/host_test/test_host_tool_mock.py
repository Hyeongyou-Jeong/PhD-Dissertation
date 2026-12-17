"""Plumbing test for quasar_host.py without hardware.

A mock device emulates the firmware command set at the NVMe-command level (write/read/0x81/0x82/0x84)
and enforces the firmware limits (4 KiB per ACT transfer, MDTS 1 MiB, LBA alignment). The 0x84 handler
reproduces cakv.c's output layout using the reference model. This checks the host tool's chunking,
offsets, header parsing and comparisons. It does NOT validate the firmware: that needs the board.
"""
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import cakv_ref as ref  # noqa: E402
import quasar_host as qh  # noqa: E402

import mmap  # noqa: E402
import ctypes  # noqa: E402


class MockCosmos(qh.Cosmos):
    def __init__(self):
        self.dev = "mock"
        self.buf = mmap.mmap(-1, 1 << 20)
        self.buf_addr = 0
        self.stats = {"cmds": 0}
        self.lba = {}
        self.ifmap = bytearray(16 << 20)
        self.ofmap = bytearray(16 << 20)

    def close(self):
        pass

    def cmd(self, opcode, data_len=0, timeout_ms=0, **c):
        self.stats["cmds"] += 1
        g = lambda k: c.get(k, 0)  # noqa: E731
        if opcode in (0x01, 0x02):
            slba, n = g("cdw10"), g("cdw12") + 1
            assert n * 4096 == data_len <= (1 << 20)
            for i in range(n):
                if opcode == 0x01:
                    self.lba[slba + i] = bytes(self.buf[i * 4096:(i + 1) * 4096])
                else:
                    self.buf[i * 4096:(i + 1) * 4096] = self.lba.get(slba + i, b"\0" * 4096)
        elif opcode in (ref.OPC_ACT_WRITE, ref.OPC_ACT_READ):
            off, n = g("cdw10"), g("cdw12")
            assert 0 < n <= 4096 and n == data_len
            if opcode == ref.OPC_ACT_WRITE:
                self.ifmap[off:off + n] = self.buf[:n]
            else:
                self.buf[:n] = bytes(self.ofmap[off:off + n])
        elif opcode == ref.OPC_CAKV:
            self._cakv(c)
        else:
            raise qh.NvmeError("bad opcode")
        return 0

    def _cakv(self, c):
        T, H, R = c["cdw12"], c["cdw13"] & 0xFF, c["cdw13"] >> 16
        P = ref.num_pages(T)
        B = min(c["cdw14"], P)
        kl, vl = c["cdw10"], c["cdw11"]

        def page(base, h, p):
            l0 = base + (h * P + p) * 4
            return b"".join(self.lba[l0 + i] for i in range(4))
        # rebuild K from the "flash" pages, queries from IFMAP
        K = np.frombuffer(b"".join(page(kl, h, p) for h in range(H) for p in range(P)), "<u2").reshape(H, P * 64, 128)[:, :T]
        Q = np.frombuffer(bytes(self.ifmap[c["cdw2"]:c["cdw2"] + H * R * 256]), "<u2").reshape(H, R, 128)
        ex = ref.select_exact(K, Q, B, c["cdw15"] & 0xFF or 7)
        o = self.ofmap
        o[ref.OUT_SEL_OFF:ref.OUT_SEL_OFF + H * B * 2] = ex["sel"].astype("<u2").tobytes()
        o[ref.OUT_SCORE_OFF:ref.OUT_SCORE_OFF + H * P * 4] = ex["scores"].astype("<f4").tobytes()
        off = ref.OUT_KV_OFF
        for base in (kl, vl):
            for h in range(H):
                for p in ex["sel"][h]:
                    o[off:off + ref.PAGE_BYTES] = page(base, h, int(p))
                    off += ref.PAGE_BYTES
        vals = dict.fromkeys(ref.HDR_FIELDS, 0)
        vals.update(magic=ref.CAKV_MAGIC, version=1, T=T, H=H, R=R, P=P, B=B, pool=7, nand_reads=H * P + H * B,
                    k_lba=kl, v_lba=vl, sel_off=ref.OUT_SEL_OFF, score_off=ref.OUT_SCORE_OFF,
                    k_off=ref.OUT_KV_OFF, v_off=ref.OUT_KV_OFF + H * B * ref.PAGE_BYTES, bytes_total=off)
        struct.pack_into("<%dI" % len(ref.HDR_FIELDS), o, 0, *[vals[k] for k in ref.HDR_FIELDS])


if __name__ == "__main__":
    qh.dev_capacity_bytes = lambda d: 0
    rng = np.random.default_rng(3)
    ok = True
    for T, H, R, bp in [(1000, 2, 32, 20), (4096, 1, 32, 10), (333, 3, 8, 50)]:
        K = ref.f32_to_bf16(rng.standard_normal((H, T, 128)).astype(np.float32))
        V = ref.f32_to_bf16(rng.standard_normal((H, T, 128)).astype(np.float32))
        Q = ref.f32_to_bf16(rng.standard_normal((H, R, 128)).astype(np.float32))
        P = ref.num_pages(T)
        B = max(1, int(np.ceil(P * bp / 100)))
        out = os.path.join(os.environ.get("MOCK_OUT", HERE), "mock_T%d" % T)
        res = qh.run_case(MockCosmos(), K, V, Q, B, 7, qh.DEFAULT_K_LBA, qh.DEFAULT_V_LBA, False, out, {"source": "mock"})
        ok &= bool(res["pass"])
    print("MOCK PLUMBING:", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)
