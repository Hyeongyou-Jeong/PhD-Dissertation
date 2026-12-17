/*
 * cakv.h - QUASAR CaKV: in-SSD per-turn KV page selection (OpenQUASAR FPGA prototype)
 *
 * NVMe vendor I/O command IO_NVM_CAKV (0x84, no data phase):
 *   CDW2  query offset in IFMAP DRAM (bytes). Queries: bf16 [H][R][128], post-RoPE,
 *         uploaded beforehand with ACT_WRITE (0x81).
 *   CDW3  output offset in OFMAP DRAM (bytes). Read back with ACT_READ (0x82).
 *   CDW10 K base LBA (multiple of 4). K page (h,p) at LBA K + (h*P + p)*4.
 *   CDW11 V base LBA (multiple of 4). Same layout as K.
 *   CDW12 T = number of prefix tokens (P = ceil(T/64) pages per head).
 *   CDW13 [7:0] H = KV heads, [31:16] R = query rows per KV head (G*S).
 *   CDW14 B = pages to select per head.
 *   CDW15 [7:0] max-pool window (0 -> 7), [15:8] flags (bit0: skip V, bit1: skip K).
 *
 * One page = 64 tokens x 128 dims x bf16 = 16 KiB = one FTL slice.
 * Scoring runs on the ARM Cortex-A9 of the SSD controller (float32), in the exact
 * operation order of QUASAR-vLLM-LMCache/quasar/cakv_ref.py:select_exact().
 * Output layout: see cakv_ref.py (OUT_*_OFF) and CAKV_HDR below.
 */
#ifndef __CAKV_H_
#define __CAKV_H_

#define IO_NVM_CAKV				0x84

#define CAKV_D_HEAD				128
#define CAKV_PAGE_TOKENS		64
#define CAKV_PAGE_BYTES			(CAKV_PAGE_TOKENS * CAKV_D_HEAD * 2)	/* 16384 */

/* Output layout (relative to OFMAP + CDW3) */
#define CAKV_OUT_HDR_OFF		0x00000
#define CAKV_OUT_SEL_OFF		0x00100
#define CAKV_OUT_SCORE_OFF		0x02000
#define CAKV_OUT_KV_OFF			0x10000

#define CAKV_MAGIC				0x564B4143u	/* 'CAKV' */
#define CAKV_VERSION			1

enum {
	CAKV_ST_OK = 0,
	CAKV_ST_BAD_PARAM = 1,
	CAKV_ST_UNMAPPED = 2,
	CAKV_ST_NO_MEMORY = 3,
	CAKV_ST_NAND_FAIL = 4,
	CAKV_ST_TEP_BUSY = 5
};

typedef struct _CAKV_HDR {
	unsigned int magic, version, status, T, H, R, P, B, pool, flags;
	unsigned int tick_hz;
	unsigned int us_kread, us_logit, us_softmax_pool, us_topk, us_vread, us_gather, us_total;
	unsigned int nand_reads, dram_hits;
	unsigned int k_lba, v_lba;
	unsigned int sel_off, score_off, k_off, v_off, bytes_total;
} CAKV_HDR;

void InitCakv(void);
/* Synchronous: runs the whole selection and posts the NVMe completion. */
void CakvExecute(unsigned int cmdSlotTag, unsigned int *cmdDword);

#endif /* __CAKV_H_ */
