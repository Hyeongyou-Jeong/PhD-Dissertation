/*
 * cakv_host.c - runs the firmware's own scoring kernel (AISSDFTL/src/gemm/cakv_core.c)
 * on the PC so its output can be compared bit-for-bit with cakv_ref.select_exact().
 *
 * usage: cakv_host <dir>   reads  dir/meta.txt ("T H R B pool"), dir/k_pages.bin, dir/q.bin
 *                          writes dir/fw_scores.bin (float32 [H][P]), dir/fw_sel.bin (uint16 [H][B])
 * k_pages.bin is the flash image [H][P][64][128] bf16 (page stride 16384, same as NAND pages).
 */
#include <stdio.h>
#include <stdlib.h>
#include "../../../OpenQUASAR/firmware/src/gemm/cakv_core.h"

static void *read_all(const char *path, size_t *n)
{
	FILE *f = fopen(path, "rb");
	void *b;
	if (!f) { fprintf(stderr, "open %s failed\n", path); exit(1); }
	fseek(f, 0, SEEK_END); *n = (size_t)ftell(f); fseek(f, 0, SEEK_SET);
	b = malloc(*n);
	if (fread(b, 1, *n, f) != *n) { fprintf(stderr, "read %s failed\n", path); exit(1); }
	fclose(f);
	return b;
}

int main(int argc, char **argv)
{
	char path[1024];
	unsigned int T, H, R, B, pool, P, h;
	size_t nk, nq;
	unsigned char *k;
	unsigned short *q, *sel;
	float *qf, *L, *w, *mp, *score;
	unsigned char *taken;
	FILE *f;

	if (argc < 2) { fprintf(stderr, "usage: cakv_host <dir>\n"); return 2; }
	snprintf(path, sizeof path, "%s/meta.txt", argv[1]);
	f = fopen(path, "r");
	if (!f || fscanf(f, "%u %u %u %u %u", &T, &H, &R, &B, &pool) != 5) { fprintf(stderr, "bad meta\n"); return 1; }
	fclose(f);
	P = (T + 63) / 64;
	if (B > P) B = P;

	snprintf(path, sizeof path, "%s/k_pages.bin", argv[1]); k = read_all(path, &nk);
	snprintf(path, sizeof path, "%s/q.bin", argv[1]); q = read_all(path, &nq);
	if (nk != (size_t)H * P * 16384 || nq != (size_t)H * R * 256) { fprintf(stderr, "size mismatch\n"); return 1; }

	qf = malloc(sizeof(float) * R * 128);
	L = malloc(sizeof(float) * (size_t)R * T);
	w = malloc(sizeof(float) * T);
	mp = malloc(sizeof(float) * T);
	score = malloc(sizeof(float) * H * P);
	sel = malloc(sizeof(unsigned short) * H * B);
	taken = malloc(P);

	cakv_core_init();
	for (h = 0; h < H; h++) {
		cakv_logits(k + (size_t)h * P * 16384, 16384, q + (size_t)h * R * 128, T, R, qf, L);
		cakv_softmax_pool_score(L, T, R, pool, w, mp, score + h * P);
		cakv_topk(score + h * P, P, B, taken, sel + h * B);
	}

	snprintf(path, sizeof path, "%s/fw_scores.bin", argv[1]);
	f = fopen(path, "wb"); fwrite(score, sizeof(float), H * P, f); fclose(f);
	snprintf(path, sizeof path, "%s/fw_sel.bin", argv[1]);
	f = fopen(path, "wb"); fwrite(sel, sizeof(unsigned short), H * B, f); fclose(f);
	printf("ok T=%u H=%u R=%u P=%u B=%u\n", T, H, R, P, B);
	return 0;
}
