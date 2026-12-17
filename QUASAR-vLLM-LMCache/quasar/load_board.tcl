# Load OpenSSD2.bit + AISSDFTL.elf (with CaKV) onto Cosmos+ over JTAG (SW5 = JTAG mode).
# Same steps as the SDK "Run As > Launch on Hardware (System Debugger)" with "Reset entire system" + "Program FPGA".
# Usage (dev PC):  F:\SDK\2019.1\bin\xsct.bat load_board.tcl
set root [file normalize [file join [file dirname [info script]] .. ..]]
set hw   [file join $root OpenSSD2_hw_platform_0]
set elf  [file join $root AISSDFTL Debug AISSDFTL.elf]

connect
after 2000
puts "targets:"; targets
targets -set -nocase -filter {name =~ "APU*"}
rst -system
after 1000
fpga -file [file join $hw OpenSSD2.bit]
source [file join $hw ps7_init.tcl]
targets -set -nocase -filter {name =~ "APU*"}
ps7_init
ps7_post_config
targets -set -nocase -filter {name =~ "*A9*#0"}
rst -processor
dow $elf
con
puts "ELF running. Watch UART (COM5, 115200): wait for 'Turn on the host PC', then reboot the experiment PC."
disconnect
