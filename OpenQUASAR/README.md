# OpenQUASAR firmware

QUASAR's in-SSD KV page selection (CaKV) as Cosmos+ OpenSSD firmware (dissertation Chapter 4 and Section 5.3). For each KV head, the controller reads the prefix's K pages from NAND, scores every 64-token page with the uploaded queries (softmax, mean over query rows, max-pool, page mean), selects the top-B pages, and returns only the selected K and V pages to the host.

OpenQUASAR adds only firmware to [OpenASTRA](../OpenASTRA): four new and three changed source files. The host side is in [`../QUASAR-vLLM-LMCache`](../QUASAR-vLLM-LMCache).

## Files

| File | Role |
|---|---|
| `firmware/src/gemm/cakv.c`, `cakv.h` | new: handler of the NVMe vendor I/O command `0x84` (CaKV) |
| `firmware/src/gemm/cakv_core.c`, `cakv_core.h` | new: platform-independent scoring kernel; the same source is compiled for the ARM core and for the bit-exact host test |
| `firmware/src/gemm/gemm_dispatcher.c` | changed: initializes CaKV; checks the GEMM flag before reading the GEMM table on NAND completions (fixes an intermittent abort at boot) |
| `firmware/src/nvme/nvme_io_cmd.c` | changed: decodes `0x84` and runs CaKV (a Cosmos+ OpenSSD file) |
| `firmware/src/nvme/nvme_main.c` | changed: queues `0x84` like the MoE GEMM command while a TEP request is active (a Cosmos+ OpenSSD file) |
| `firmware/Debug/src/gemm/subdir.mk` | changed: builds the new files; the scoring kernel at `-O2` with NEON |
| `firmware/diffs_vs_OpenASTRA/` | unified diffs of the changed files against the OpenASTRA firmware |

All other firmware source files are identical to OpenASTRA's.

## Commands per layer

| Opcode | Command | Data |
|---|---|---|
| `0x81` | activation write (from OpenASTRA) | queries, bf16 `[H][R][128]`, at most 4 KiB per command |
| `0x84` | CaKV select (new, no data phase) | CDW10/11: K/V base LBA; CDW12: prefix tokens T; CDW13: KV heads H and query rows R; CDW14: pages per head B; CDW15: max-pool window and flags |
| `0x82` | activation read (from OpenASTRA) | result header, then the selected K and V pages, at most 4 KiB per command |

The `0x84` fields are documented in `cakv.h`; the output layout (header, selected page indices, page scores, selected K and V) is in `../QUASAR-vLLM-LMCache/quasar/cakv_ref.py`.

## Build

Copy the files over the OpenASTRA firmware tree (same relative paths under `AISSDFTL/`) and build it as OpenASTRA (Xilinx SDK 2019.1). `cakv.c` and `cakv_core.c` must be compiled without `-ffast-math`: the scoring is bit-exact with the reference `select_exact()` in `cakv_ref.py`, which `../QUASAR-vLLM-LMCache/quasar/host_test` checks.

## License

GPL-3.0. `nvme_io_cmd.c` and `nvme_main.c` are Cosmos+ OpenSSD files (Copyright (c) 2016 Hanyang University ENC Lab), modified for CaKV; the diffs in `firmware/diffs_vs_OpenASTRA/` show the changes.
