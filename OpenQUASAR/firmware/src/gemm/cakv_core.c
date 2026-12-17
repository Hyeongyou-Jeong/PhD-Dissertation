/*
 * cakv_core.c - platform-independent CaKV scoring kernel (see cakv_core.h).
 *
 * Bit-exact contract with QUASAR-vLLM-LMCache/quasar/cakv_ref.py:select_exact():
 * every float32 operation and every reduction order below is mirrored there.
 * Do not reorder arithmetic. Compile without -ffast-math / with /fp:strict.
 * On Cortex-A9 (VFPv3, no FMA) and x86-64 SSE the results are identical.
 */
#if defined(__GNUC__) && !defined(__clang__)
#pragma GCC optimize ("O2", "no-fast-math")
#endif
#include "cakv_core.h"

typedef union { unsigned int u; float f; } cakv_f32;

static float s_scale, s_cutoff, s_log2e, s_ln2hi, s_ln2lo;
static float s_c0, s_c1, s_c2, s_c3, s_c4, s_c5, s_c6;

static float f32bits(unsigned int u) { cakv_f32 c; c.u = u; return c.f; }

static float bf2f(unsigned short b)
{
	cakv_f32 c;
	c.u = ((unsigned int)b) << 16;
	return c.f;
}

void cakv_core_init(void)
{
	s_scale  = f32bits(0x3db504f3u);	/* 1/sqrt(128) */
	s_cutoff = f32bits(0xc2700000u);	/* -60 */
	s_log2e  = f32bits(0x3fb8aa3bu);
	s_ln2hi  = f32bits(0x3f317200u);
	s_ln2lo  = f32bits(0x35bfbe8eu);
	s_c0 = f32bits(0x3f800000u);
	s_c1 = f32bits(0x3f800000u);
	s_c2 = f32bits(0x3f000000u);
	s_c3 = f32bits(0x3e2aaaabu);
	s_c4 = f32bits(0x3d2aaaabu);
	s_c5 = f32bits(0x3c088889u);
	s_c6 = f32bits(0x3ab60b61u);
}

/* Deterministic float32 exp for x <= 0 (mirrors cakv_ref.exp_det). */
float cakv_expf(float x)
{
	float t, nf, r, p;
	int n;
	cakv_f32 sc;

	if (x < s_cutoff)
		return 0.0f;
	t = x * s_log2e;
	t = t + 0.5f;
	n = (int)t;
	if ((float)n > t)
		n--;
	nf = (float)n;
	r = x - nf * s_ln2hi;
	r = r - nf * s_ln2lo;
	p = s_c6;
	p = p * r + s_c5;
	p = p * r + s_c4;
	p = p * r + s_c3;
	p = p * r + s_c2;
	p = p * r + s_c1;
	p = p * r + s_c0;
	sc.u = ((unsigned int)(n + 127)) << 23;
	return p * sc.f;
}

#if defined(__arm__) && defined(__GNUC__) && !defined(__clang__) && !defined(CAKV_NO_NEON)
#include <arm_neon.h>
#define CAKV_HAVE_NEON 1
/* [OpenQUASAR 2026-12-15] NEON logits: 4 tokens in the lanes x 8 query rows.
 * ARMv7 Advanced SIMD VMLA is NOT fused (product rounded, then sum rounded), so each lane does
 * exactly acc = acc + q[d]*k[d] for d = 0..127 in order, like the scalar loop and cakv_ref.py.
 * Only difference: NEON flushes denormals to zero; bf16 activations/products never reach the
 * denormal range (|x| < 1.2e-38), and the board run compares against numpy bit-exactly.
 * Returns the number of tokens handled (T rounded down to a multiple of 4). */
#define CAKV_NEON_CHUNK 4	/* 4-token groups per chunk (16 tokens): an 8-row Q block (4 KB) is reused from L1 */
static float s_kT[CAKV_NEON_CHUNK][CAKV_CORE_D_HEAD * 4] __attribute__((aligned(16)));

__attribute__((target("fpu=neon"), optimize("O2", "no-fast-math")))
static unsigned int cakv_logits_neon(const unsigned char *kbase, unsigned int pageStrideBytes,
		const float *qf, unsigned int T, unsigned int R, float *L)
{
	unsigned int t, r, d, j, g, ng;
	for (t = 0; t + 4 <= T; t += 4 * ng) {
		ng = (T - t) / 4;
		if (ng > CAKV_NEON_CHUNK)
			ng = CAKV_NEON_CHUNK;
		/* software prefetch (PLD) of the next chunk's K rows (K buffer is cacheable) */
		if (t + 8 * CAKV_NEON_CHUNK <= T) {
			unsigned int pj, pl;
			for (pj = 4 * CAKV_NEON_CHUNK; pj < 8 * CAKV_NEON_CHUNK; pj++) {
				const unsigned char *pr = kbase + ((t + pj) / CAKV_CORE_PAGE_TOKENS) * pageStrideBytes +
					((t + pj) % CAKV_CORE_PAGE_TOKENS) * CAKV_CORE_D_HEAD * 2;
				for (pl = 0; pl < CAKV_CORE_D_HEAD * 2; pl += 32)
					__builtin_prefetch(pr + pl);
			}
		}
		for (g = 0; g < ng; g++) {
			/* bf16 -> f32 bits (b << 16, same as bf2f) and 4x4 transpose in registers (vtrn + vcombine):
			 * s_kT[g][d*4 + j] = K[t+4g+j][d]. Pure bit moves, so the values are exactly the scalar ones. */
			const unsigned short *kr[4];
			unsigned int tg = t + 4 * g;
			for (j = 0; j < 4; j++)
				kr[j] = (const unsigned short *)(kbase + ((tg + j) / CAKV_CORE_PAGE_TOKENS) * pageStrideBytes +
					((tg + j) % CAKV_CORE_PAGE_TOKENS) * CAKV_CORE_D_HEAD * 2);
			for (d = 0; d < CAKV_CORE_D_HEAD; d += 8) {
				uint16x8_t v0 = vld1q_u16(kr[0] + d), v1 = vld1q_u16(kr[1] + d);
				uint16x8_t v2 = vld1q_u16(kr[2] + d), v3 = vld1q_u16(kr[3] + d);
				uint32x4x2_t lo01 = vtrnq_u32(vshll_n_u16(vget_low_u16(v0), 16), vshll_n_u16(vget_low_u16(v1), 16));
				uint32x4x2_t lo23 = vtrnq_u32(vshll_n_u16(vget_low_u16(v2), 16), vshll_n_u16(vget_low_u16(v3), 16));
				uint32x4x2_t hi01 = vtrnq_u32(vshll_n_u16(vget_high_u16(v0), 16), vshll_n_u16(vget_high_u16(v1), 16));
				uint32x4x2_t hi23 = vtrnq_u32(vshll_n_u16(vget_high_u16(v2), 16), vshll_n_u16(vget_high_u16(v3), 16));
				uint32_t *o = (uint32_t *)(s_kT[g] + d * 4);
				vst1q_u32(o + 0,  vcombine_u32(vget_low_u32(lo01.val[0]),  vget_low_u32(lo23.val[0])));
				vst1q_u32(o + 4,  vcombine_u32(vget_low_u32(lo01.val[1]),  vget_low_u32(lo23.val[1])));
				vst1q_u32(o + 8,  vcombine_u32(vget_high_u32(lo01.val[0]), vget_high_u32(lo23.val[0])));
				vst1q_u32(o + 12, vcombine_u32(vget_high_u32(lo01.val[1]), vget_high_u32(lo23.val[1])));
				vst1q_u32(o + 16, vcombine_u32(vget_low_u32(hi01.val[0]),  vget_low_u32(hi23.val[0])));
				vst1q_u32(o + 20, vcombine_u32(vget_low_u32(hi01.val[1]),  vget_low_u32(hi23.val[1])));
				vst1q_u32(o + 24, vcombine_u32(vget_high_u32(hi01.val[0]), vget_high_u32(hi23.val[0])));
				vst1q_u32(o + 28, vcombine_u32(vget_high_u32(hi01.val[1]), vget_high_u32(hi23.val[1])));
			}
		}
		r = 0;
		for (; r + 8 <= R; r += 8) {
			const float *q0 = qf + r * CAKV_CORE_D_HEAD;
			const float *q1 = q0 + CAKV_CORE_D_HEAD, *q2 = q1 + CAKV_CORE_D_HEAD, *q3 = q2 + CAKV_CORE_D_HEAD;
			const float *q4 = q3 + CAKV_CORE_D_HEAD, *q5 = q4 + CAKV_CORE_D_HEAD, *q6 = q5 + CAKV_CORE_D_HEAD;
			const float *q7 = q6 + CAKV_CORE_D_HEAD;
			for (g = 0; g < ng; g++) {
				const float *kT = s_kT[g];
				float *Lo = L + r * T + t + 4 * g;
				float32x4_t a0 = vdupq_n_f32(0.0f), a1 = a0, a2 = a0, a3 = a0, a4 = a0, a5 = a0, a6 = a0, a7 = a0;
				for (d = 0; d < CAKV_CORE_D_HEAD; d += 2) {
					float32x4_t k0 = vld1q_f32(kT + d * 4);
					float32x4_t k1 = vld1q_f32(kT + d * 4 + 4);
					float32x2_t x0 = vld1_f32(q0 + d), x1 = vld1_f32(q1 + d), x2 = vld1_f32(q2 + d), x3 = vld1_f32(q3 + d);
					float32x2_t x4 = vld1_f32(q4 + d), x5 = vld1_f32(q5 + d), x6 = vld1_f32(q6 + d), x7 = vld1_f32(q7 + d);
					a0 = vmlaq_lane_f32(a0, k0, x0, 0); a1 = vmlaq_lane_f32(a1, k0, x1, 0);
					a2 = vmlaq_lane_f32(a2, k0, x2, 0); a3 = vmlaq_lane_f32(a3, k0, x3, 0);
					a4 = vmlaq_lane_f32(a4, k0, x4, 0); a5 = vmlaq_lane_f32(a5, k0, x5, 0);
					a6 = vmlaq_lane_f32(a6, k0, x6, 0); a7 = vmlaq_lane_f32(a7, k0, x7, 0);
					a0 = vmlaq_lane_f32(a0, k1, x0, 1); a1 = vmlaq_lane_f32(a1, k1, x1, 1);
					a2 = vmlaq_lane_f32(a2, k1, x2, 1); a3 = vmlaq_lane_f32(a3, k1, x3, 1);
					a4 = vmlaq_lane_f32(a4, k1, x4, 1); a5 = vmlaq_lane_f32(a5, k1, x5, 1);
					a6 = vmlaq_lane_f32(a6, k1, x6, 1); a7 = vmlaq_lane_f32(a7, k1, x7, 1);
				}
				vst1q_f32(Lo + 0 * T, vmulq_n_f32(a0, s_scale));
				vst1q_f32(Lo + 1 * T, vmulq_n_f32(a1, s_scale));
				vst1q_f32(Lo + 2 * T, vmulq_n_f32(a2, s_scale));
				vst1q_f32(Lo + 3 * T, vmulq_n_f32(a3, s_scale));
				vst1q_f32(Lo + 4 * T, vmulq_n_f32(a4, s_scale));
				vst1q_f32(Lo + 5 * T, vmulq_n_f32(a5, s_scale));
				vst1q_f32(Lo + 6 * T, vmulq_n_f32(a6, s_scale));
				vst1q_f32(Lo + 7 * T, vmulq_n_f32(a7, s_scale));
			}
		}
		for (; r < R; r++) {
			const float *qr = qf + r * CAKV_CORE_D_HEAD;
			for (g = 0; g < ng; g++) {
				const float *kT = s_kT[g];
				float32x4_t a = vdupq_n_f32(0.0f);
				for (d = 0; d < CAKV_CORE_D_HEAD; d += 2) {
					float32x2_t x = vld1_f32(qr + d);
					a = vmlaq_lane_f32(a, vld1q_f32(kT + d * 4), x, 0);
					a = vmlaq_lane_f32(a, vld1q_f32(kT + d * 4 + 4), x, 1);
				}
				vst1q_f32(L + r * T + t + 4 * g, vmulq_n_f32(a, s_scale));
			}
		}
	}
	return t;
}

/* NEON version of cakv_expf(x - m) for 4 values at a time; every operation is the scalar one in the
 * same order (non-fused vmul/vadd/vsub, vcvt truncation toward zero). Inputs are cut off at -60, so
 * all intermediates and results are normal floats and NEON's flush-to-zero never applies. */
__attribute__((target("fpu=neon"), optimize("O2", "no-fast-math")))
static unsigned int cakv_exp_row_neon(float *Lr, unsigned int T, float m)
{
	unsigned int t;
	const float32x4_t vm = vdupq_n_f32(m), cut = vdupq_n_f32(s_cutoff), l2e = vdupq_n_f32(s_log2e);
	const float32x4_t half = vdupq_n_f32(0.5f), lhi = vdupq_n_f32(s_ln2hi), llo = vdupq_n_f32(s_ln2lo);
	const float32x4_t c0 = vdupq_n_f32(s_c0), c1 = vdupq_n_f32(s_c1), c2 = vdupq_n_f32(s_c2), c3 = vdupq_n_f32(s_c3);
	const float32x4_t c4 = vdupq_n_f32(s_c4), c5 = vdupq_n_f32(s_c5), c6 = vdupq_n_f32(s_c6);
	const int32x4_t b127 = vdupq_n_s32(127);
	for (t = 0; t + 4 <= T; t += 4) {
		float32x4_t x = vsubq_f32(vld1q_f32(Lr + t), vm);
		uint32x4_t keep = vcgeq_f32(x, cut);			/* !(x < cutoff) */
		float32x4_t tt = vaddq_f32(vmulq_f32(x, l2e), half);
		int32x4_t n = vcvtq_s32_f32(tt);			/* (int)t, toward zero */
		n = vaddq_s32(n, vreinterpretq_s32_u32(vcgtq_f32(vcvtq_f32_s32(n), tt)));	/* n-- if (float)n > t */
		float32x4_t nf = vcvtq_f32_s32(n);
		float32x4_t r = vsubq_f32(x, vmulq_f32(nf, lhi));
		float32x4_t p;
		r = vsubq_f32(r, vmulq_f32(nf, llo));
		p = vaddq_f32(vmulq_f32(c6, r), c5);
		p = vaddq_f32(vmulq_f32(p, r), c4);
		p = vaddq_f32(vmulq_f32(p, r), c3);
		p = vaddq_f32(vmulq_f32(p, r), c2);
		p = vaddq_f32(vmulq_f32(p, r), c1);
		p = vaddq_f32(vmulq_f32(p, r), c0);
		p = vmulq_f32(p, vreinterpretq_f32_s32(vshlq_n_s32(vaddq_s32(n, b127), 23)));
		vst1q_f32(Lr + t, vreinterpretq_f32_u32(vandq_u32(vreinterpretq_u32_f32(p), keep)));
	}
	return t;
}
#endif

/* Page copy used by the gather step (destination is the uncached OFMAP region). NEON moves 64 B per
 * iteration with 16-byte accesses instead of the word-sized stores of memcpy. Pure data copy. */
#ifdef CAKV_HAVE_NEON
__attribute__((target("fpu=neon"), optimize("O2")))
void cakv_copy(void *dst, const void *src, unsigned int bytes)
{
	unsigned char *d = (unsigned char *)dst;
	const unsigned char *s = (const unsigned char *)src;
	unsigned int i;
	for (i = 0; i + 64 <= bytes; i += 64) {
		uint8x16_t a = vld1q_u8(s + i), b = vld1q_u8(s + i + 16), c = vld1q_u8(s + i + 32), e = vld1q_u8(s + i + 48);
		vst1q_u8(d + i, a);
		vst1q_u8(d + i + 16, b);
		vst1q_u8(d + i + 32, c);
		vst1q_u8(d + i + 48, e);
	}
	for (; i < bytes; i++)
		d[i] = s[i];
}
#else
void cakv_copy(void *dst, const void *src, unsigned int bytes)
{
	unsigned char *d = (unsigned char *)dst;
	const unsigned char *s = (const unsigned char *)src;
	unsigned int i;
	for (i = 0; i < bytes; i++)
		d[i] = s[i];
}
#endif

void cakv_logits(const unsigned char *kbase, unsigned int pageStrideBytes,
		const unsigned short *q, unsigned int T, unsigned int R, float *qf, float *L)
{
	unsigned int t, r, d;
	float kf[CAKV_CORE_D_HEAD];
	float kf2[CAKV_CORE_D_HEAD];

	for (r = 0; r < R; r++)
		for (d = 0; d < CAKV_CORE_D_HEAD; d++)
			qf[r * CAKV_CORE_D_HEAD + d] = bf2f(q[r * CAKV_CORE_D_HEAD + d]);

	/* [OpenQUASAR 2026-12-15] 8 independent accumulators (4 query rows x 2 tokens) hide the VFP
	 * multiply-accumulate latency. Every single output still does acc = acc + q[d]*k[d] for
	 * d = 0..127 in order, so results are bit-identical to the plain loop below / cakv_ref.py. */
	t = 0;
#ifdef CAKV_HAVE_NEON
	t = cakv_logits_neon(kbase, pageStrideBytes, qf, T, R, L);   /* tokens [0, t); the rest below */
#endif
	for (; t + 2 <= T; t += 2) {
		const unsigned short *k0 = (const unsigned short *)(kbase +
			(t / CAKV_CORE_PAGE_TOKENS) * pageStrideBytes + (t % CAKV_CORE_PAGE_TOKENS) * CAKV_CORE_D_HEAD * 2);
		const unsigned short *k1 = (const unsigned short *)(kbase +
			((t + 1) / CAKV_CORE_PAGE_TOKENS) * pageStrideBytes + ((t + 1) % CAKV_CORE_PAGE_TOKENS) * CAKV_CORE_D_HEAD * 2);
		for (d = 0; d < CAKV_CORE_D_HEAD; d++) {
			kf[d] = bf2f(k0[d]);
			kf2[d] = bf2f(k1[d]);
		}
		r = 0;
		for (; r + 4 <= R; r += 4) {
			const float *q0 = qf + r * CAKV_CORE_D_HEAD;
			const float *q1 = q0 + CAKV_CORE_D_HEAD;
			const float *q2 = q1 + CAKV_CORE_D_HEAD;
			const float *q3 = q2 + CAKV_CORE_D_HEAD;
			float a0 = 0.0f, a1 = 0.0f, a2 = 0.0f, a3 = 0.0f;
			float b0 = 0.0f, b1 = 0.0f, b2 = 0.0f, b3 = 0.0f;
			for (d = 0; d < CAKV_CORE_D_HEAD; d++) {
				float x = kf[d], y = kf2[d];
				a0 = a0 + q0[d] * x; b0 = b0 + q0[d] * y;
				a1 = a1 + q1[d] * x; b1 = b1 + q1[d] * y;
				a2 = a2 + q2[d] * x; b2 = b2 + q2[d] * y;
				a3 = a3 + q3[d] * x; b3 = b3 + q3[d] * y;
			}
			L[(r + 0) * T + t] = a0 * s_scale; L[(r + 0) * T + t + 1] = b0 * s_scale;
			L[(r + 1) * T + t] = a1 * s_scale; L[(r + 1) * T + t + 1] = b1 * s_scale;
			L[(r + 2) * T + t] = a2 * s_scale; L[(r + 2) * T + t + 1] = b2 * s_scale;
			L[(r + 3) * T + t] = a3 * s_scale; L[(r + 3) * T + t + 1] = b3 * s_scale;
		}
		for (; r < R; r++) {
			const float *qr = qf + r * CAKV_CORE_D_HEAD;
			float a = 0.0f, b = 0.0f;
			for (d = 0; d < CAKV_CORE_D_HEAD; d++) {
				a = a + qr[d] * kf[d];
				b = b + qr[d] * kf2[d];
			}
			L[r * T + t] = a * s_scale;
			L[r * T + t + 1] = b * s_scale;
		}
	}

	for (; t < T; t++) {
		const unsigned short *krow = (const unsigned short *)(kbase +
			(t / CAKV_CORE_PAGE_TOKENS) * pageStrideBytes + (t % CAKV_CORE_PAGE_TOKENS) * CAKV_CORE_D_HEAD * 2);
		for (d = 0; d < CAKV_CORE_D_HEAD; d++)
			kf[d] = bf2f(krow[d]);
		for (r = 0; r < R; r++) {
			const float *qr = qf + r * CAKV_CORE_D_HEAD;
			float acc = 0.0f;
			for (d = 0; d < CAKV_CORE_D_HEAD; d++)
				acc = acc + qr[d] * kf[d];
			L[r * T + t] = acc * s_scale;
		}
	}
}

void cakv_softmax_pool_score(float *L, unsigned int T, unsigned int R, unsigned int pool,
		float *w, float *mp, float *score)
{
	unsigned int t, r, p;
	unsigned int half = pool / 2;
	unsigned int P = (T + CAKV_CORE_PAGE_TOKENS - 1) / CAKV_CORE_PAGE_TOKENS;

	for (t = 0; t < T; t++)
		w[t] = 0.0f;
	for (r = 0; r < R; r++) {
		float *Lr = L + r * T;
		float m = Lr[0];
		float s = 0.0f;
		for (t = 1; t < T; t++)
			if (Lr[t] > m)
				m = Lr[t];
		t = 0;
#ifdef CAKV_HAVE_NEON
		t = cakv_exp_row_neon(Lr, T, m);	/* Lr[t] = expf(Lr[t] - m) for t < returned count */
		{
			unsigned int u;
			for (u = 0; u < t; u++)		/* sum stays sequential in t order */
				s = s + Lr[u];
		}
#endif
		for (; t < T; t++) {
			float e = cakv_expf(Lr[t] - m);
			Lr[t] = e;
			s = s + e;
		}
		for (t = 0; t < T; t++)
			w[t] = w[t] + Lr[t] / s;
	}
	for (t = 0; t < T; t++)
		w[t] = w[t] / (float)R;

	for (t = 0; t < T; t++) {
		unsigned int lo = (t >= half) ? t - half : 0;
		unsigned int hi = (t + half < T) ? t + half : T - 1;
		unsigned int i;
		float m = w[lo];
		for (i = lo + 1; i <= hi; i++)
			if (w[i] > m)
				m = w[i];
		mp[t] = m;
	}

	for (p = 0; p < P; p++) {
		unsigned int a = p * CAKV_CORE_PAGE_TOKENS;
		unsigned int b = a + CAKV_CORE_PAGE_TOKENS;
		float s = 0.0f;
		if (b > T)
			b = T;
		for (t = a; t < b; t++)
			s = s + mp[t];
		score[p] = s / (float)(b - a);
	}
}

void cakv_topk(const float *score, unsigned int P, unsigned int B, unsigned char *taken, unsigned short *sel)
{
	unsigned int p, j;

	if (B > P)
		B = P;
	for (p = 0; p < P; p++)
		taken[p] = 0;
	for (j = 0; j < B; j++) {
		int best = -1;
		for (p = 0; p < P; p++) {
			if (taken[p])
				continue;
			if (best < 0 || score[p] > score[(unsigned int)best])
				best = (int)p;
		}
		taken[best] = 1;
	}
	j = 0;
	for (p = 0; p < P; p++)
		if (taken[p])
			sel[j++] = (unsigned short)p;
}
