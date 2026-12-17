/*
 * cakv_core.h - platform-independent CaKV scoring kernel.
 * Shared verbatim by the firmware (cakv.c) and the host bit-exactness test
 * (QUASAR-vLLM-LMCache/quasar/host_test). No Xilinx headers here.
 */
#ifndef __CAKV_CORE_H_
#define __CAKV_CORE_H_

#define CAKV_CORE_D_HEAD		128
#define CAKV_CORE_PAGE_TOKENS	64

void cakv_core_init(void);
void cakv_copy(void *dst, const void *src, unsigned int bytes);
float cakv_expf(float x);

/* L[r*T + t] = (sum_{d asc} q[r,d] * k[t,d]) * (1/sqrt(128)).
 * kbase: page 0 of this head; page p starts at kbase + p*pageStrideBytes; token rows of 256 B.
 * q: bf16 [R][128]. qf: scratch float [R][128]. */
void cakv_logits(const unsigned char *kbase, unsigned int pageStrideBytes,
		const unsigned short *q, unsigned int T, unsigned int R, float *qf, float *L);

/* Row softmax (in place on L), w = mean over rows, max-pool, per-page mean -> score[P]. */
void cakv_softmax_pool_score(float *L, unsigned int T, unsigned int R, unsigned int pool,
		float *w, float *mp, float *score);

/* Top-B pages (score desc, ties -> lower index), written ascending to sel[B]. taken: scratch [P]. */
void cakv_topk(const float *score, unsigned int P, unsigned int B, unsigned char *taken, unsigned short *sel);

#endif
