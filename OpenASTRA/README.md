# OpenASTRA

The ASTRA-MoE prototype on the Cosmos+ OpenSSD board (dissertation Chapter 3 and Section 5.2).

The host sends one vendor NVMe MoE command per MoE layer. OpenASTRA adds hardware to the Cosmos+ controller to run it: the NVMe data and command path and the EPU (MoE compute core) in the FPGA, with the expert buffer in the controller DRAM and the expert weights in the NAND flash. Its firmware also provides the activation-write (`0x81`) and activation-read (`0x82`) commands that OpenQUASAR reuses.

## Status

The controller hardware (Vivado project and RTL) and the full firmware tree are being prepared for release in this folder. OpenQUASAR's firmware changes, which apply on top of this firmware, are already in [`../OpenQUASAR`](../OpenQUASAR).

## License

GPL-3.0, as Cosmos+ OpenSSD, on which it is built.
