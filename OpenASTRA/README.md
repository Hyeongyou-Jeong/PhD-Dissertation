# OpenASTRA

The ASTRA-MoE prototype on the Cosmos+ OpenSSD board (dissertation Chapter 3 and Section 5.2).

The host sends one vendor NVMe MoE command per MoE layer. OpenASTRA adds hardware to the Cosmos+ controller to run it: the NVMe data and command path and the EPU (MoE compute core) in the FPGA, with the expert buffer in the controller DRAM and the expert weights in the NAND flash. Its firmware also provides the activation-write (`0x81`) and activation-read (`0x82`) commands that [OpenQUASAR](../OpenQUASAR) reuses.

## Contents

```
OpenASTRA/
├── hardware/
│   ├── OpenAISSD/                  Vivado project
│   │   ├── OpenAISSD.xpr
│   │   └── OpenAISSD.srcs/
│   │       ├── sources_1/bd/OpenSSD2/      block design (.bd), IP configurations (ip/*/*.xci), HDL wrapper
│   │       ├── sources_1/uProgROM_v2.0.coe  dispatcher microcode ROM
│   │       └── implementation/             pin maps and timing constraints (.xdc)
│   └── ip_repo/                    Cosmos+ OpenSSD IP cores used by the block design
│       ├── Tiger4NSC/                  NAND storage controller
│       ├── BCHSharedKESforTiger4/      shared BCH key-equation solver
│       ├── V2NFC100DDR/                NAND flash controller
│       └── Interface/                  bus interface definitions
└── firmware/
    ├── AISSDFTL/                   firmware (Xilinx SDK application project)
    │   ├── src/                        Cosmos+ FTL, NVMe host interface, linker script (lscript.ld)
    │   │   ├── nvme/                       NVMe command handling, including the MoE and activation commands
    │   │   └── gemm/                       TEP scheduler, GEMM dispatcher and EPU driver
    │   └── Debug/                      makefiles (makefile, *.mk)
    └── OpenSSD2_hw_platform_0/     hardware platform for the SDK: system.hdf and ps7_init files
```

### Not included

- **EPU IP core.** The block design instantiates the EPU as the IP `user:dma_axi_simple:1.0`. Its RTL is built on third-party code that is not available under a GPL-compatible license, so it is not in this repository. Vivado reports the IP as missing until a compatible core is added to the IP repository.
- **Cosmos+ NVMe host controller IP** (`ENCLab:ip:NVMeHostController:2.0.0`). It is distributed under its own BSD-style license with an advertising clause, which is not GPL-compatible, so it is not copied here. Take it from the [Cosmos+ OpenSSD](https://github.com/Cosmos-OpenSSD/Cosmos-plus-OpenSSD) release (2Ch8Way-1.0.3 IP repository) and put it in `hardware/ip_repo/NVMeHostController/`.
- **Bitstream and binaries.** `firmware/OpenSSD2_hw_platform_0/system.hdf` is the hardware handoff without the bitstream. No bitstream, ELF or other build output is committed.

## Build

Requirements: Vivado and Xilinx SDK 2019.1, and a Cosmos+ OpenSSD board (Zynq-7000 `xc7z045ffg900-3`).

### Hardware

1. Add the NVMe host controller and EPU IP cores to `hardware/ip_repo/` (see above).
2. Open `hardware/OpenAISSD/OpenAISSD.xpr` in Vivado 2019.1. The project's IP repository is `hardware/ip_repo`.
3. Run **Reports > Report IP Status** and upgrade the IPs if Vivado asks, then generate the output products of the block design `OpenSSD2`.
4. Run synthesis and implementation, and generate the bitstream.
5. **File > Export > Export Hardware**, with the bitstream included.

### Firmware

1. Start Xilinx SDK 2019.1 with `OpenASTRA/firmware` as the workspace.
2. **File > Import > General > Existing Projects into Workspace**, select `OpenASTRA/firmware`, and import `AISSDFTL` and `OpenSSD2_hw_platform_0`. To use hardware you built from `hardware/`, create the hardware platform from your exported `.hdf` instead.
3. **File > New > Board Support Package**: name `AISSDFTL_bsp`, hardware platform `OpenSSD2_hw_platform_0`, CPU `ps7_cortexa9_0`, OS `standalone`. The makefiles expect the BSP at `../../AISSDFTL_bsp` from `AISSDFTL/Debug`.
4. Build `AISSDFTL` (Debug configuration). The output is `AISSDFTL/Debug/AISSDFTL.elf`.

### Run

Program the FPGA with the bitstream, initialize the processing system (`ps7_init.tcl`), and run `AISSDFTL.elf` on `ps7_cortexa9_0`, for example with an SDK **Launch on Hardware (System Debugger)** configuration. The host then sees the board as an NVMe device.

## Applying OpenQUASAR

[OpenQUASAR](../OpenQUASAR) adds QUASAR's in-SSD KV page selection (CaKV) on top of this firmware: four new source files, three changed source files and one changed makefile. In a POSIX shell (for example Git Bash), from this folder:

```sh
cd firmware
git apply -p1 ../../OpenQUASAR/firmware/diffs_vs_OpenASTRA/*.diff
cp ../../OpenQUASAR/firmware/src/gemm/cakv.c ../../OpenQUASAR/firmware/src/gemm/cakv.h \
   ../../OpenQUASAR/firmware/src/gemm/cakv_core.c ../../OpenQUASAR/firmware/src/gemm/cakv_core.h \
   AISSDFTL/src/gemm/
```

Then build the firmware as above. The firmware files keep their original line endings, mixed CRLF and LF; `.gitattributes` turns off line-ending conversion so that the diffs apply on any platform.

## License

GPL-3.0 (see [LICENSE](LICENSE)), as Cosmos+ OpenSSD, on which it is built. Files from Cosmos+ OpenSSD keep their original headers (Copyright Hanyang University ENC Lab). Files generated by the Xilinx tools (the HDL wrapper and the `ps7_init` files) keep their Xilinx headers.
