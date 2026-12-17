# QUASAR on vLLM + LMCache

The host side of OpenQUASAR (dissertation Section 5.3). vLLM serves the requests and LMCache keeps their KV in host DRAM (L1) and on the Cosmos+ OpenSSD (L2). For a prefix found only on the SSD, the QUASAR connector has the SSD select the KV pages per layer ([CaKV firmware](../OpenQUASAR)) and moves only the selected K/V to the host. vLLM's own paged attention kernel then runs over the selected pages.

No vLLM source file is changed. LMCache gets one 9-line patch: an L1-only lookup, used to route a request to LMCache (prefix in host DRAM) or to QUASAR (prefix only on the SSD).

## Contents

| Path | Role |
|---|---|
| `quasar/bprime/quasar_mp_connector.py` | `QuasarMPConnector`, a subclass of LMCache's `LMCacheMPConnector`: stores per-layer K/V pages on the SSD, routes by tier, and runs the per-layer selection (0x81 / 0x84 / 0x82) |
| `quasar/bprime/stack_bp.sh` | starts the stack in Docker: LMCache MP server with the Cosmos+ L2 adapter, and vLLM with the QUASAR connector |
| `quasar/bprime/bp_client.py`, `demo_ab.py`, `demo_bp.py` | clients: two-turn agent conversation; the step-by-step demo (LMCache L2 vs QUASAR) |
| `quasar/lmcache_cosmos/cosmos_l2_adapter.py` | LMCache L2 adapter that stores LMCache's KV chunks on the Cosmos+ board with standard NVMe reads and writes |
| `quasar/lmcache_cosmos/stack.sh`, `demo_client.py` | the baseline stack (vLLM + LMCache + Cosmos+ L2, no QUASAR) and its client |
| `quasar/quasar_host.py` | host library and tool: NVMe passthrough, K/V page writes, query upload (0x81), CaKV (0x84), result read (0x82) |
| `quasar/cakv_ref.py` | reference of the selection in numpy; `select_exact()` matches the firmware bit for bit |
| `quasar/gen_case.py`, `check_case.py`, `cases/` | build and check a real-model test case (HF model on CPU) |
| `quasar/host_test/` | bit-exact test of the firmware scoring kernel on x86, and a mock-device test |
| `quasar/vllm_quasar/` | an earlier standalone vLLM plugin path without LMCache (stage B) |
| `quasar/load_board.tcl` | programs the FPGA and starts the firmware over JTAG (xsct) |
| `lmcache_patches/` | the L1-only lookup patch and the Dockerfile that applies it |
| `docker/Dockerfile` | vLLM CPU image with LMCache 0.5.9 |

## Setup

Hardware: a Cosmos+ OpenSSD board running OpenASTRA with the [OpenQUASAR firmware](../OpenQUASAR), attached to a Linux experiment PC as an NVMe device. The tools write only to a device whose model string contains "Cosmos".

1. Build the images (from this folder):
   ```
   docker build -t quasar/vllm-lmcache-cpu:0.3 docker/
   docker build -f lmcache_patches/Dockerfile.quasar04 -t quasar/vllm-lmcache-cpu:0.4 .
   ```
2. Copy `quasar/` to `~/quasar` on the experiment PC; the stack scripts mount it into the containers.
3. Check the board from the host: `sudo python3 quasar_host.py info`, then `sudo python3 quasar_host.py selftest`.
4. Start the stack and run the demo:
   ```
   cd ~/quasar/bprime
   LMC_CHUNK=64 MAX_LEN=8192 ./stack_bp.sh up
   python3 demo_ab.py --salt DEMO1 --store-only   # turn 0: store the long context
   python3 demo_ab.py --salt DEMO1                # turn 1: LMCache L2 vs QUASAR, step by step
   ./stack_bp.sh down
   ```

`cases/needle_L14/` holds only the case description (`meta.json`); `gen_case.py` regenerates its arrays.

## Prototype limits

vLLM's CPU backend with Qwen3-0.6B (bf16), one request at a time (`--max-num-seqs 1`), the whole prompt in one prefill step, `--block-size 64` (one vLLM block of one head is one 16 KiB page), and one stored prefix. CaKV runs on the board's ARM core, and the data moves with 4 KiB activation commands instead of peer-to-peer DMA. Dissertation Table 5.7 lists what the target system needs instead.

## License

Apache-2.0.
