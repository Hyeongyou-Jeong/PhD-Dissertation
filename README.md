# Accelerating Large Language Model Serving Systems with Computational SSDs: Code

Code for the PhD dissertation of Hyeonggyu Jeong, Hanyang University.

The dissertation presents two computational-SSD designs for LLM serving: **ASTRA-MoE** (in-storage expert execution for long-context MoE inference) and **QUASAR** (in-storage per-turn KV selection for agentic LLM serving). Both are prototyped on the Cosmos+ OpenSSD FPGA board, as OpenASTRA and OpenQUASAR (dissertation Chapter 5).

| Folder | Contents | Dissertation | License |
|---|---|---|---|
| [`OpenASTRA/`](OpenASTRA/) | ASTRA-MoE prototype on Cosmos+ OpenSSD: controller hardware (FPGA) and firmware | Ch. 3, Sec. 5.2 | GPL-3.0 |
| [`OpenQUASAR/`](OpenQUASAR/) | QUASAR's in-SSD KV page selection (CaKV, NVMe vendor command `0x84`): four new and three changed firmware files on top of OpenASTRA | Ch. 4, Sec. 5.3 | GPL-3.0 |
| [`QUASAR-vLLM-LMCache/`](QUASAR-vLLM-LMCache/) | QUASAR on vLLM + LMCache: host library, KV connector, LMCache L2 adapter and patch, demo client | Ch. 4, Sec. 5.3 | Apache-2.0 |

`OpenQUASAR/` and `QUASAR-vLLM-LMCache/` are the code that runs the demonstration in the dissertation (Fig. 5.4). `OpenASTRA/` is being prepared for release; see its README.

## How the parts fit

```
 vLLM (CPU backend)                      LMCache MP server
   QuasarMPConnector  ── L1 hit ──────▶    L1: host DRAM
        │                                  L2: CosmosL2Adapter ──┐
        │ SSD hit: per layer                                     │ NVMe read/write
        │ 0x81 queries ▶ 0x84 select ▶ 0x82 selected K/V         │
        ▼                                                        ▼
 ┌──────────────────────── Cosmos+ OpenSSD board ─────────────────────────┐
 │ OpenASTRA controller hardware + firmware (NVMe, FTL, 0x81 / 0x82)      │
 │ + OpenQUASAR firmware: CaKV (0x84) scores K pages read from NAND and   │
 │   returns only the selected K/V pages                                  │
 └────────────────────────────────────────────────────────────────────────┘
```

## Prototype scope

These are research prototypes. The serving stack runs vLLM's CPU backend with Qwen3-0.6B and one request at a time, and CaKV runs on the board's ARM core. The target systems and their performance are evaluated by simulation in Chapters 3 and 4 of the dissertation; the prototypes show that the command paths work end to end, not the target performance.
