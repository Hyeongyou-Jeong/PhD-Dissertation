"""Bit-exactness test: firmware scoring kernel (cakv_core.c, compiled for the PC) vs cakv_ref.select_exact().

Also reports how far the firmware-exact float32 pipeline is from the plain float64 algorithm.
usage: python -I test_core_bitexact.py <cakv_host.exe> <work_dir>
"""
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import cakv_ref as ref  # noqa: E402


def make_case(rng, T, H, R, kind):
    if kind == "random":
        K = rng.standard_normal((H, T, 128)).astype(np.float32)
        Q = rng.standard_normal((H, R, 128)).astype(np.float32)
    else:  # "peaky": a few hot tokens, closer to real attention
        K = rng.standard_normal((H, T, 128)).astype(np.float32) * 0.5
        Q = rng.standard_normal((H, R, 128)).astype(np.float32)
        hot = rng.choice(T, size=max(3, T // 50), replace=False)
        for h in range(H):
            K[h, hot] += 2.0 * Q[h].mean(axis=0) / (np.linalg.norm(Q[h].mean(axis=0)) + 1e-6) * 4
    return ref.f32_to_bf16(K), ref.f32_to_bf16(Q)


def main():
    exe, work = sys.argv[1], sys.argv[2]
    rng = np.random.default_rng(1234)
    cases = [
        (64, 1, 4, 1, 7, "random"), (100, 2, 8, 1, 7, "random"),
        (333, 2, 6, 3, 7, "random"), (129, 1, 13, 2, 7, "peaky"), (3200, 1, 52, 10, 7, "peaky"), (1000, 2, 16, 4, 7, "peaky"),
        (2048, 2, 32, 7, 7, "peaky"), (4096, 1, 128, 13, 7, "peaky"), (777, 3, 12, 5, 3, "random"),
        (4096, 2, 128, 13, 7, "random"),
    ]
    all_ok = True
    for i, (T, H, R, B, pool, kind) in enumerate(cases):
        d = os.path.join(work, "case%02d" % i)
        os.makedirs(d, exist_ok=True)
        Kb, Qb = make_case(rng, T, H, R, kind)
        open(os.path.join(d, "k_pages.bin"), "wb").write(ref.kv_to_pages(Kb))
        open(os.path.join(d, "q.bin"), "wb").write(ref.query_bytes(Qb))
        open(os.path.join(d, "meta.txt"), "w").write("%d %d %d %d %d\n" % (T, H, R, B, pool))
        subprocess.run([exe, d], check=True, stdout=subprocess.DEVNULL)
        P = ref.num_pages(T)
        Bc = min(B, P)
        fw_sc = np.fromfile(os.path.join(d, "fw_scores.bin"), dtype="<f4").reshape(H, P)
        fw_sel = np.fromfile(os.path.join(d, "fw_sel.bin"), dtype="<u2").reshape(H, Bc)
        ex = ref.select_exact(Kb, Qb, B, pool)
        f64 = ref.select_fp64(Kb, Qb, B, pool)
        bits_equal = np.array_equal(fw_sc.view(np.uint32), ex["scores"].view(np.uint32))
        sel_equal = np.array_equal(fw_sel, ex["sel"])
        overlap = np.mean([len(set(a) & set(b)) / len(a) for a, b in zip(ex["sel"].tolist(), f64["sel"].tolist())])
        rel = np.max(np.abs(ex["scores"] - f64["scores"]) / (np.abs(f64["scores"]) + 1e-30))
        ok = bits_equal and sel_equal
        all_ok &= ok
        print("case%02d T=%5d H=%d R=%3d B=%2d pool=%d %-6s | fw==ref bits: %s, sel: %s | vs fp64: sel overlap %.3f, max rel err %.2e"
              % (i, T, H, R, Bc, pool, kind, bits_equal, sel_equal, overlap, rel))
    print("ALL BIT-EXACT" if all_ok else "MISMATCH")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
