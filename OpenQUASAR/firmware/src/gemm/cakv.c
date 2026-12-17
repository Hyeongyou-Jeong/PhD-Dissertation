/*
 * cakv.c - QUASAR CaKV in-SSD KV page selection (OpenQUASAR FPGA prototype)
 *
 * Flow per command (one transformer layer), mirroring paper Fig. 4(a):
 *   (2) scan all candidate K pages from NAND into controller DRAM
 *   (3) score on the controller (ARM Cortex-A9, float32) and select top-B pages per KV head
 *   (4) read only the selected V pages from NAND, gather selected K from the DRAM copy
 *   (5) place selected K/V in OFMAP DRAM; host reads them with ACT_READ (0x82)
 *
 * Bit-exact contract: every float32 operation and reduction order below matches
 * QUASAR-vLLM-LMCache/quasar/cakv_ref.py:select_exact(). Do not reorder arithmetic.
 * Build: this file is compiled with -O2 (no -ffast-math); VFPv3 has no FMA, so
 * results are identical to the -O0 build and to the numpy reference.
 */
#pragma GCC optimize ("O2", "no-fast-math")
#include "xil_printf.h"
#include "xtime_l.h"
#include "xil_cache.h"
#include "string.h"

#include "cakv.h"
#include "cakv_core.h"
#include "tep.h"
#include "npu_driver.h"

#include "../nvme/host_lld.h"
#include "../nvme/nvme.h"
#include "../memory_map.h"
#include "../request_format.h"
#include "../request_allocation.h"
#include "../request_schedule.h"
#include "../address_translation.h"
#include "../data_buffer.h"
#include "../ftl_config.h"

/* ---------------------------------------------------------------- memory plan */
/* NAND DMA destinations: uncached DRAM (0x0020_0000 .. 0x17FF_FFFF is uncached). */
#define CAKV_PAGE_STRIDE		(BYTES_PER_DATA_REGION_OF_SLICE + 0x100)	/* + spare: NAND read writes 256 B spare after data */
/* [OpenQUASAR 2026-12-15] K scan buffer moved from 0x0400_0000 (MMU: strongly-ordered, uncached -> every
 * K load was a DRAM round trip) into the cached CPU scratch. NAND DMA writes it; coherence is kept with a
 * full D-cache clean+invalidate before and after the K scan (see CakvCommand). */
#define CAKV_KBUF_BASE			0x38000000u
#define CAKV_KBUF_END			0x3FF00000u
#define CAKV_VSTAGE_BASE		0x0C000000u
#define CAKV_VSTAGE_END			0x10000000u
/* CPU-only scratch: cached DRAM (0x1800_0000 .. 0x3FFF_FFFF), above FTL management tables. */
#define CAKV_SCR_BASE			0x30000000u
#define CAKV_QF_ADDR			(CAKV_SCR_BASE + 0x00000000u)	/* float [R][128]   <= 1 MiB */
#define CAKV_W_ADDR				(CAKV_SCR_BASE + 0x00100000u)	/* float [T]        <= 1 MiB */
#define CAKV_MP_ADDR			(CAKV_SCR_BASE + 0x00200000u)	/* float [T]        <= 1 MiB */
#define CAKV_LOGIT_ADDR			(CAKV_SCR_BASE + 0x00300000u)	/* float [R][T] */
#define CAKV_SCR_END			CAKV_KBUF_BASE				/* logits end where the K buffer starts */

#define CAKV_MAX_R				2048
#define CAKV_MAX_T				(0x00100000u / 4)
#define CAKV_MAX_P				4096
#define CAKV_READ_BATCH			32

#define OFMAP_REGION_BYTES		(WEIGHT_BUFFER_BASE_ADDR - OFMAP_BUFFER_BASE_ADDR)
#define IFMAP_REGION_BYTES		(OFMAP_BUFFER_BASE_ADDR - IFMAP_BUFFER_BASE_ADDR)

_Static_assert(FTL_MANAGEMENT_END_ADDR < CAKV_SCR_BASE, "CaKV scratch overlaps FTL management tables");
_Static_assert(CAKV_KBUF_BASE >= WEIGHT_BUFFER_BASE_ADDR + 2 * BYTES_PER_DATA_REGION_OF_SLICE + 0x100, "CaKV K buffer overlaps TEP weight slots");
_Static_assert(CAKV_VSTAGE_END <= DATA_BUFFER_BASE_ADDR, "CaKV V staging overlaps FTL data buffer");

extern P_DATA_BUF_HASH_TABLE dataBufHashTablePtr;	/* data_buffer.c (header declares a different name) */

static unsigned int g_cakvScratchOk;
static unsigned char g_taken[CAKV_MAX_P];

static unsigned int CakvUs(XTime t0, XTime t1)
{
	unsigned long long d = (unsigned long long)(t1 - t0);
	return (unsigned int)((d * 1000000ull) / (unsigned long long)COUNTS_PER_SECOND);
}

/* ---------------------------------------------------------------- page fetch */
/* Read-only lookup in the write-back data buffer (no LRU update). */
static unsigned int CakvBufLookup(unsigned int lsa)
{
	unsigned int e = dataBufHashTablePtr->dataBufHash[FindDataBufHashTableEntry(lsa)].headEntry;
	while (e != DATA_BUF_NONE) {
		if (dataBufMapPtr->dataBuf[e].logicalSliceAddr == lsa)
			return e;
		e = dataBufMapPtr->dataBuf[e].hashNextEntry;
	}
	return DATA_BUF_NONE;
}

typedef struct {
	unsigned int cmdSlotTag;
	unsigned int issued;
	unsigned int nandReads;
	unsigned int dramHits;
} CAKV_FETCH;

/* Fetch one 16 KiB slice into dst. Returns 0 or CAKV_ST_*. */
static int CakvFetchSlice(CAKV_FETCH *f, unsigned int lsa, unsigned int dst)
{
	unsigned int e, vsa, reqSlotTag;

	if (lsa >= SLICES_PER_SSD)
		return CAKV_ST_BAD_PARAM;

	e = CakvBufLookup(lsa);
	if (e != DATA_BUF_NONE) {
		/* Newest copy still sits in the write-back buffer: use it (counted, reported to host). */
		memcpy((void *)dst, (void *)(DATA_BUFFER_BASE_ADDR + e * BYTES_PER_DATA_REGION_OF_SLICE), BYTES_PER_DATA_REGION_OF_SLICE);
		f->dramHits++;
		return CAKV_ST_OK;
	}

	vsa = logicalSliceMapPtr->logicalSlice[lsa].virtualSliceAddr;
	if (vsa == VSA_NONE)
		return CAKV_ST_UNMAPPED;

	reqSlotTag = GetFromFreeReqQ();
	reqPoolPtr->reqPool[reqSlotTag].reqType = REQ_TYPE_NAND;
	reqPoolPtr->reqPool[reqSlotTag].reqCode = REQ_CODE_READ;
	reqPoolPtr->reqPool[reqSlotTag].nvmeCmdSlotTag = f->cmdSlotTag;
	reqPoolPtr->reqPool[reqSlotTag].logicalSliceAddr = lsa;
	reqPoolPtr->reqPool[reqSlotTag].reqOpt.dataBufFormat = REQ_OPT_DATA_BUF_ADDR;
	reqPoolPtr->reqPool[reqSlotTag].reqOpt.nandAddr = REQ_OPT_NAND_ADDR_VSA;
	reqPoolPtr->reqPool[reqSlotTag].reqOpt.nandEcc = REQ_OPT_NAND_ECC_ON;
	reqPoolPtr->reqPool[reqSlotTag].reqOpt.nandEccWarning = REQ_OPT_NAND_ECC_WARNING_OFF;
	reqPoolPtr->reqPool[reqSlotTag].reqOpt.rowAddrDependencyCheck = REQ_OPT_ROW_ADDR_DEPENDENCY_CHECK;
	reqPoolPtr->reqPool[reqSlotTag].reqOpt.blockSpace = REQ_OPT_BLOCK_SPACE_MAIN;
	reqPoolPtr->reqPool[reqSlotTag].reqOpt.gemmCmd = 0;
	reqPoolPtr->reqPool[reqSlotTag].dataBufInfo.addr = dst;
	reqPoolPtr->reqPool[reqSlotTag].nandInfo.virtualSliceAddr = vsa;
	SelectLowLevelReqQ(reqSlotTag);

	f->nandReads++;
	if (++f->issued >= CAKV_READ_BATCH) {
		SyncAllLowLevelReqDone();
		f->issued = 0;
	}
	return CAKV_ST_OK;
}

static void CakvFetchDrain(CAKV_FETCH *f)
{
	SyncAllLowLevelReqDone();
	f->issued = 0;
}

/* ---------------------------------------------------------------- init */
void InitCakv(void)
{
	cakv_core_init();
	g_cakvScratchOk = (FTL_MANAGEMENT_END_ADDR < CAKV_SCR_BASE) ? 1 : 0;
	xil_printf("[CAKV] init: opcode 0x%x, FTL mgmt end 0x%x, scratch 0x%x %s\r\n",
		IO_NVM_CAKV, (unsigned int)FTL_MANAGEMENT_END_ADDR, CAKV_SCR_BASE,
		g_cakvScratchOk ? "OK" : "OVERLAP -> CaKV disabled");
}

/* ---------------------------------------------------------------- main entry */
static void CakvFinish(unsigned int cmdSlotTag, CAKV_HDR *hdrOut, CAKV_HDR *hdr)
{
	NVME_COMPLETION cpl;

	if (hdrOut)
		memcpy(hdrOut, hdr, sizeof(CAKV_HDR));

	cpl.statusFieldWord = 0;
	if (hdr->status != CAKV_ST_OK) {
		cpl.statusField.SCT = SCT_GENERIC_COMMAND_STATUS;
		cpl.statusField.SC = (hdr->status == CAKV_ST_BAD_PARAM) ? SC_INVALID_FIELD_IN_COMMAND : SC_INTERNAL_DEVICE_ERROR;
		xil_printf("[CAKV] error status=%u\r\n", hdr->status);
	}
	set_auto_nvme_cpl(cmdSlotTag, 0, cpl.statusFieldWord);
}

void CakvExecute(unsigned int cmdSlotTag, unsigned int *dw)
{
	CAKV_HDR hdr;
	CAKV_HDR *hdrOut = 0;
	CAKV_FETCH fetch;
	XTime tStart, t0, t1;
	unsigned int qOff, outOff, kLba, vLba, T, H, R, B, P, pool, flags;
	unsigned int h, p, j, st;
	unsigned int outBase, kOut, vOut, bytesTotal;
	unsigned short *qsrc;
	float *qf = (float *)CAKV_QF_ADDR;
	float *w = (float *)CAKV_W_ADDR;
	float *mp = (float *)CAKV_MP_ADDR;
	float *L = (float *)CAKV_LOGIT_ADDR;
	float *scoreOut;
	unsigned short *selOut;

	XTime_GetTime(&tStart);
	memset(&hdr, 0, sizeof(hdr));
	memset(&fetch, 0, sizeof(fetch));
	fetch.cmdSlotTag = cmdSlotTag;

	qOff = dw[2];
	outOff = dw[3];
	kLba = dw[10];
	vLba = dw[11];
	T = dw[12];
	H = dw[13] & 0xFF;
	R = (dw[13] >> 16) & 0xFFFF;
	B = dw[14];
	pool = dw[15] & 0xFF;
	flags = (dw[15] >> 8) & 0xFF;
	if (pool == 0)
		pool = 7;
	P = (T + CAKV_PAGE_TOKENS - 1) / CAKV_PAGE_TOKENS;
	if (B > P)
		B = P;

	hdr.magic = CAKV_MAGIC;
	hdr.version = CAKV_VERSION;
	hdr.T = T; hdr.H = H; hdr.R = R; hdr.P = P; hdr.B = B; hdr.pool = pool; hdr.flags = flags;
	hdr.tick_hz = COUNTS_PER_SECOND;
	hdr.k_lba = kLba; hdr.v_lba = vLba;
	hdr.sel_off = CAKV_OUT_SEL_OFF;
	hdr.score_off = CAKV_OUT_SCORE_OFF;
	hdr.k_off = (flags & 2) ? 0 : CAKV_OUT_KV_OFF;
	hdr.v_off = (flags & 1) ? 0 : CAKV_OUT_KV_OFF + ((flags & 2) ? 0 : H * B * CAKV_PAGE_BYTES);
	bytesTotal = CAKV_OUT_KV_OFF + (((flags & 2) ? 0 : 1) + ((flags & 1) ? 0 : 1)) * H * B * CAKV_PAGE_BYTES;
	hdr.bytes_total = bytesTotal;

	/* ---- parameter / memory checks */
	if ((outOff & 3) == 0 && outOff + CAKV_OUT_KV_OFF <= OFMAP_REGION_BYTES)
		hdrOut = (CAKV_HDR *)(OFMAP_BUFFER_BASE_ADDR + outOff);

	if (TepIsActive()) {
		hdr.status = CAKV_ST_TEP_BUSY;
		CakvFinish(cmdSlotTag, hdrOut, &hdr);
		return;
	}
	if (!g_cakvScratchOk) {
		hdr.status = CAKV_ST_NO_MEMORY;
		CakvFinish(cmdSlotTag, hdrOut, &hdr);
		return;
	}
	if (T == 0 || H == 0 || R == 0 || B == 0 || R > CAKV_MAX_R || T > CAKV_MAX_T || P > CAKV_MAX_P ||
		(kLba % NVME_BLOCKS_PER_SLICE) != 0 || (vLba % NVME_BLOCKS_PER_SLICE) != 0 ||
		(qOff & 1) != 0 || !hdrOut ||
		(unsigned long long)qOff + (unsigned long long)H * R * CAKV_D_HEAD * 2 > IFMAP_REGION_BYTES ||
		(unsigned long long)outOff + bytesTotal > OFMAP_REGION_BYTES ||
		H * P * 4 > (CAKV_OUT_KV_OFF - CAKV_OUT_SCORE_OFF) ||
		H * B * 2 > (CAKV_OUT_SCORE_OFF - CAKV_OUT_SEL_OFF)) {
		hdr.status = CAKV_ST_BAD_PARAM;
		CakvFinish(cmdSlotTag, hdrOut, &hdr);
		return;
	}
	if ((unsigned long long)H * P * CAKV_PAGE_STRIDE > (CAKV_KBUF_END - CAKV_KBUF_BASE) ||
		(unsigned long long)H * B * CAKV_PAGE_STRIDE > (CAKV_VSTAGE_END - CAKV_VSTAGE_BASE) ||
		(unsigned long long)R * T * 4 > (CAKV_SCR_END - CAKV_LOGIT_ADDR)) {
		hdr.status = CAKV_ST_NO_MEMORY;
		CakvFinish(cmdSlotTag, hdrOut, &hdr);
		return;
	}

	outBase = OFMAP_BUFFER_BASE_ADDR + outOff;
	selOut = (unsigned short *)(outBase + CAKV_OUT_SEL_OFF);
	scoreOut = (float *)(outBase + CAKV_OUT_SCORE_OFF);
	kOut = outBase + hdr.k_off;
	vOut = outBase + hdr.v_off;
	qsrc = (unsigned short *)(IFMAP_BUFFER_BASE_ADDR + qOff);

	/* ---- (2) full K scan: NAND -> controller DRAM (cached scratch) */
	XTime_GetTime(&t0);
	Xil_DCacheFlush();	/* no K-buffer line may be dirty/valid while NAND DMA writes it */
	for (h = 0; h < H; h++) {
		for (p = 0; p < P; p++) {
			st = CakvFetchSlice(&fetch, kLba / NVME_BLOCKS_PER_SLICE + h * P + p,
					CAKV_KBUF_BASE + (h * P + p) * CAKV_PAGE_STRIDE);
			if (st != CAKV_ST_OK) {
				CakvFetchDrain(&fetch);
				hdr.status = st;
				CakvFinish(cmdSlotTag, hdrOut, &hdr);
				return;
			}
		}
	}
	CakvFetchDrain(&fetch);
	Xil_DCacheFlush();	/* drop anything cached during the DMA; write back pages copied from the write buffer */
	XTime_GetTime(&t1);
	hdr.us_kread = CakvUs(t0, t1);

	/* ---- (3) scoring and selection, one KV head at a time */
	for (h = 0; h < H; h++) {
		/* logits (shared kernel, cakv_core.c) */
		XTime_GetTime(&t0);
		cakv_logits((const unsigned char *)(CAKV_KBUF_BASE + h * P * CAKV_PAGE_STRIDE), CAKV_PAGE_STRIDE,
				qsrc + h * R * CAKV_D_HEAD, T, R, qf, L);
		XTime_GetTime(&t1);
		hdr.us_logit += CakvUs(t0, t1);

		/* softmax -> mean over rows -> max-pool -> page mean */
		XTime_GetTime(&t0);
		cakv_softmax_pool_score(L, T, R, pool, w, mp, scoreOut + h * P);
		XTime_GetTime(&t1);
		hdr.us_softmax_pool += CakvUs(t0, t1);

		/* top-B pages, ascending */
		XTime_GetTime(&t0);
		cakv_topk(scoreOut + h * P, P, B, g_taken, selOut + h * B);
		XTime_GetTime(&t1);
		hdr.us_topk += CakvUs(t0, t1);
	}

	/* ---- (4) selected V: NAND reads of selected pages only */
	XTime_GetTime(&t0);
	if (!(flags & 1)) {
		for (h = 0; h < H; h++) {
			for (j = 0; j < B; j++) {
				p = selOut[h * B + j];
				st = CakvFetchSlice(&fetch, vLba / NVME_BLOCKS_PER_SLICE + h * P + p,
						CAKV_VSTAGE_BASE + (h * B + j) * CAKV_PAGE_STRIDE);
				if (st != CAKV_ST_OK) {
					CakvFetchDrain(&fetch);
					hdr.status = st;
					CakvFinish(cmdSlotTag, hdrOut, &hdr);
					return;
				}
			}
		}
		CakvFetchDrain(&fetch);
	}
	XTime_GetTime(&t1);
	hdr.us_vread = CakvUs(t0, t1);

	/* ---- (5) gather selected K (from DRAM copy) and V into the output region */
	XTime_GetTime(&t0);
	for (h = 0; h < H; h++) {
		for (j = 0; j < B; j++) {
			p = selOut[h * B + j];
			if (!(flags & 2))
				cakv_copy((void *)(kOut + (h * B + j) * CAKV_PAGE_BYTES),
					(void *)(CAKV_KBUF_BASE + (h * P + p) * CAKV_PAGE_STRIDE), CAKV_PAGE_BYTES);
			if (!(flags & 1))
				cakv_copy((void *)(vOut + (h * B + j) * CAKV_PAGE_BYTES),
					(void *)(CAKV_VSTAGE_BASE + (h * B + j) * CAKV_PAGE_STRIDE), CAKV_PAGE_BYTES);
		}
	}
	XTime_GetTime(&t1);
	hdr.us_gather = CakvUs(t0, t1);

	hdr.nand_reads = fetch.nandReads;
	hdr.dram_hits = fetch.dramHits;
	hdr.status = CAKV_ST_OK;
	XTime_GetTime(&t1);
	hdr.us_total = CakvUs(tStart, t1);

	/* [OpenQUASAR 2026-12-15] short line (< 64 B = UART TX FIFO): the former ~190-char line blocked
	 * the single-threaded firmware ~16 ms per command at 115200 baud before the completion was posted.
	 * The full per-step timings are in the output header (hdr) that the host reads. */
	xil_printf("[CAKV] T%u H%u R%u B%u %uus n%u w%u\r\n",
		T, H, R, B, hdr.us_total, hdr.nand_reads, hdr.dram_hits);

	CakvFinish(cmdSlotTag, hdrOut, &hdr);
}
