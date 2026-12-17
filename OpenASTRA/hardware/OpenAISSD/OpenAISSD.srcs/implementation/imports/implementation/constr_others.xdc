

create_debug_core u_ila_0 ila
set_property ALL_PROBE_SAME_MU true [get_debug_cores u_ila_0]
set_property ALL_PROBE_SAME_MU_CNT 4 [get_debug_cores u_ila_0]
set_property C_ADV_TRIGGER true [get_debug_cores u_ila_0]
set_property C_DATA_DEPTH 4096 [get_debug_cores u_ila_0]
set_property C_EN_STRG_QUAL true [get_debug_cores u_ila_0]
set_property C_INPUT_PIPE_STAGES 0 [get_debug_cores u_ila_0]
set_property C_TRIGIN_EN false [get_debug_cores u_ila_0]
set_property C_TRIGOUT_EN false [get_debug_cores u_ila_0]
set_property port_width 1 [get_debug_ports u_ila_0/clk]
connect_debug_port u_ila_0/clk [get_nets [list PS/inst/FCLK_CLK0]]
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe0]
set_property port_width 8 [get_debug_ports u_ila_0/probe0]
connect_debug_port u_ila_0/probe0 [get_nets [list {NPU/M_AWLEN[0]} {NPU/M_AWLEN[1]} {NPU/M_AWLEN[2]} {NPU/M_AWLEN[3]} {NPU/M_AWLEN[4]} {NPU/M_AWLEN[5]} {NPU/M_AWLEN[6]} {NPU/M_AWLEN[7]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe1]
set_property port_width 8 [get_debug_ports u_ila_0/probe1]
connect_debug_port u_ila_0/probe1 [get_nets [list {NPU/S_ARLEN[0]} {NPU/S_ARLEN[1]} {NPU/S_ARLEN[2]} {NPU/S_ARLEN[3]} {NPU/S_ARLEN[4]} {NPU/S_ARLEN[5]} {NPU/S_ARLEN[6]} {NPU/S_ARLEN[7]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe2]
set_property port_width 32 [get_debug_ports u_ila_0/probe2]
connect_debug_port u_ila_0/probe2 [get_nets [list {NPU/S_RDATA[0]} {NPU/S_RDATA[1]} {NPU/S_RDATA[2]} {NPU/S_RDATA[3]} {NPU/S_RDATA[4]} {NPU/S_RDATA[5]} {NPU/S_RDATA[6]} {NPU/S_RDATA[7]} {NPU/S_RDATA[8]} {NPU/S_RDATA[9]} {NPU/S_RDATA[10]} {NPU/S_RDATA[11]} {NPU/S_RDATA[12]} {NPU/S_RDATA[13]} {NPU/S_RDATA[14]} {NPU/S_RDATA[15]} {NPU/S_RDATA[16]} {NPU/S_RDATA[17]} {NPU/S_RDATA[18]} {NPU/S_RDATA[19]} {NPU/S_RDATA[20]} {NPU/S_RDATA[21]} {NPU/S_RDATA[22]} {NPU/S_RDATA[23]} {NPU/S_RDATA[24]} {NPU/S_RDATA[25]} {NPU/S_RDATA[26]} {NPU/S_RDATA[27]} {NPU/S_RDATA[28]} {NPU/S_RDATA[29]} {NPU/S_RDATA[30]} {NPU/S_RDATA[31]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe3]
set_property port_width 2 [get_debug_ports u_ila_0/probe3]
connect_debug_port u_ila_0/probe3 [get_nets [list {NPU/S_ARBURST[0]} {NPU/S_ARBURST[1]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe4]
set_property port_width 1 [get_debug_ports u_ila_0/probe4]
connect_debug_port u_ila_0/probe4 [get_nets [list {NPU/S_BRESP[1]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe5]
set_property port_width 3 [get_debug_ports u_ila_0/probe5]
connect_debug_port u_ila_0/probe5 [get_nets [list {NPU/S_ARSIZE[0]} {NPU/S_ARSIZE[1]} {NPU/S_ARSIZE[2]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe6]
set_property port_width 4 [get_debug_ports u_ila_0/probe6]
connect_debug_port u_ila_0/probe6 [get_nets [list {NPU/M_WSTRB[0]} {NPU/M_WSTRB[1]} {NPU/M_WSTRB[2]} {NPU/M_WSTRB[3]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe7]
set_property port_width 8 [get_debug_ports u_ila_0/probe7]
connect_debug_port u_ila_0/probe7 [get_nets [list {NPU/S_AWLEN[0]} {NPU/S_AWLEN[1]} {NPU/S_AWLEN[2]} {NPU/S_AWLEN[3]} {NPU/S_AWLEN[4]} {NPU/S_AWLEN[5]} {NPU/S_AWLEN[6]} {NPU/S_AWLEN[7]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe8]
set_property port_width 32 [get_debug_ports u_ila_0/probe8]
connect_debug_port u_ila_0/probe8 [get_nets [list {NPU/M_AWADDR[0]} {NPU/M_AWADDR[1]} {NPU/M_AWADDR[2]} {NPU/M_AWADDR[3]} {NPU/M_AWADDR[4]} {NPU/M_AWADDR[5]} {NPU/M_AWADDR[6]} {NPU/M_AWADDR[7]} {NPU/M_AWADDR[8]} {NPU/M_AWADDR[9]} {NPU/M_AWADDR[10]} {NPU/M_AWADDR[11]} {NPU/M_AWADDR[12]} {NPU/M_AWADDR[13]} {NPU/M_AWADDR[14]} {NPU/M_AWADDR[15]} {NPU/M_AWADDR[16]} {NPU/M_AWADDR[17]} {NPU/M_AWADDR[18]} {NPU/M_AWADDR[19]} {NPU/M_AWADDR[20]} {NPU/M_AWADDR[21]} {NPU/M_AWADDR[22]} {NPU/M_AWADDR[23]} {NPU/M_AWADDR[24]} {NPU/M_AWADDR[25]} {NPU/M_AWADDR[26]} {NPU/M_AWADDR[27]} {NPU/M_AWADDR[28]} {NPU/M_AWADDR[29]} {NPU/M_AWADDR[30]} {NPU/M_AWADDR[31]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe9]
set_property port_width 4 [get_debug_ports u_ila_0/probe9]
connect_debug_port u_ila_0/probe9 [get_nets [list {NPU/M_ARID[0]} {NPU/M_ARID[1]} {NPU/M_ARID[2]} {NPU/M_ARID[3]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe10]
set_property port_width 32 [get_debug_ports u_ila_0/probe10]
connect_debug_port u_ila_0/probe10 [get_nets [list {NPU/M_ARADDR[0]} {NPU/M_ARADDR[1]} {NPU/M_ARADDR[2]} {NPU/M_ARADDR[3]} {NPU/M_ARADDR[4]} {NPU/M_ARADDR[5]} {NPU/M_ARADDR[6]} {NPU/M_ARADDR[7]} {NPU/M_ARADDR[8]} {NPU/M_ARADDR[9]} {NPU/M_ARADDR[10]} {NPU/M_ARADDR[11]} {NPU/M_ARADDR[12]} {NPU/M_ARADDR[13]} {NPU/M_ARADDR[14]} {NPU/M_ARADDR[15]} {NPU/M_ARADDR[16]} {NPU/M_ARADDR[17]} {NPU/M_ARADDR[18]} {NPU/M_ARADDR[19]} {NPU/M_ARADDR[20]} {NPU/M_ARADDR[21]} {NPU/M_ARADDR[22]} {NPU/M_ARADDR[23]} {NPU/M_ARADDR[24]} {NPU/M_ARADDR[25]} {NPU/M_ARADDR[26]} {NPU/M_ARADDR[27]} {NPU/M_ARADDR[28]} {NPU/M_ARADDR[29]} {NPU/M_ARADDR[30]} {NPU/M_ARADDR[31]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe11]
set_property port_width 1 [get_debug_ports u_ila_0/probe11]
connect_debug_port u_ila_0/probe11 [get_nets [list {NPU/M_AWSIZE[1]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe12]
set_property port_width 32 [get_debug_ports u_ila_0/probe12]
connect_debug_port u_ila_0/probe12 [get_nets [list {NPU/M_WDATA[0]} {NPU/M_WDATA[1]} {NPU/M_WDATA[2]} {NPU/M_WDATA[3]} {NPU/M_WDATA[4]} {NPU/M_WDATA[5]} {NPU/M_WDATA[6]} {NPU/M_WDATA[7]} {NPU/M_WDATA[8]} {NPU/M_WDATA[9]} {NPU/M_WDATA[10]} {NPU/M_WDATA[11]} {NPU/M_WDATA[12]} {NPU/M_WDATA[13]} {NPU/M_WDATA[14]} {NPU/M_WDATA[15]} {NPU/M_WDATA[16]} {NPU/M_WDATA[17]} {NPU/M_WDATA[18]} {NPU/M_WDATA[19]} {NPU/M_WDATA[20]} {NPU/M_WDATA[21]} {NPU/M_WDATA[22]} {NPU/M_WDATA[23]} {NPU/M_WDATA[24]} {NPU/M_WDATA[25]} {NPU/M_WDATA[26]} {NPU/M_WDATA[27]} {NPU/M_WDATA[28]} {NPU/M_WDATA[29]} {NPU/M_WDATA[30]} {NPU/M_WDATA[31]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe13]
set_property port_width 4 [get_debug_ports u_ila_0/probe13]
connect_debug_port u_ila_0/probe13 [get_nets [list {NPU/M_AWID[0]} {NPU/M_AWID[1]} {NPU/M_AWID[2]} {NPU/M_AWID[3]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe14]
set_property port_width 32 [get_debug_ports u_ila_0/probe14]
connect_debug_port u_ila_0/probe14 [get_nets [list {NPU/M_RDATA[0]} {NPU/M_RDATA[1]} {NPU/M_RDATA[2]} {NPU/M_RDATA[3]} {NPU/M_RDATA[4]} {NPU/M_RDATA[5]} {NPU/M_RDATA[6]} {NPU/M_RDATA[7]} {NPU/M_RDATA[8]} {NPU/M_RDATA[9]} {NPU/M_RDATA[10]} {NPU/M_RDATA[11]} {NPU/M_RDATA[12]} {NPU/M_RDATA[13]} {NPU/M_RDATA[14]} {NPU/M_RDATA[15]} {NPU/M_RDATA[16]} {NPU/M_RDATA[17]} {NPU/M_RDATA[18]} {NPU/M_RDATA[19]} {NPU/M_RDATA[20]} {NPU/M_RDATA[21]} {NPU/M_RDATA[22]} {NPU/M_RDATA[23]} {NPU/M_RDATA[24]} {NPU/M_RDATA[25]} {NPU/M_RDATA[26]} {NPU/M_RDATA[27]} {NPU/M_RDATA[28]} {NPU/M_RDATA[29]} {NPU/M_RDATA[30]} {NPU/M_RDATA[31]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe15]
set_property port_width 8 [get_debug_ports u_ila_0/probe15]
connect_debug_port u_ila_0/probe15 [get_nets [list {NPU/M_ARLEN[0]} {NPU/M_ARLEN[1]} {NPU/M_ARLEN[2]} {NPU/M_ARLEN[3]} {NPU/M_ARLEN[4]} {NPU/M_ARLEN[5]} {NPU/M_ARLEN[6]} {NPU/M_ARLEN[7]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe16]
set_property port_width 8 [get_debug_ports u_ila_0/probe16]
connect_debug_port u_ila_0/probe16 [get_nets [list {NPU/S_ARADDR[0]} {NPU/S_ARADDR[1]} {NPU/S_ARADDR[2]} {NPU/S_ARADDR[3]} {NPU/S_ARADDR[4]} {NPU/S_ARADDR[5]} {NPU/S_ARADDR[6]} {NPU/S_ARADDR[7]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe17]
set_property port_width 8 [get_debug_ports u_ila_0/probe17]
connect_debug_port u_ila_0/probe17 [get_nets [list {NPU/S_AWADDR[0]} {NPU/S_AWADDR[1]} {NPU/S_AWADDR[2]} {NPU/S_AWADDR[3]} {NPU/S_AWADDR[4]} {NPU/S_AWADDR[5]} {NPU/S_AWADDR[6]} {NPU/S_AWADDR[7]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe18]
set_property port_width 1 [get_debug_ports u_ila_0/probe18]
connect_debug_port u_ila_0/probe18 [get_nets [list {NPU/M_ARSIZE[1]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe19]
set_property port_width 3 [get_debug_ports u_ila_0/probe19]
connect_debug_port u_ila_0/probe19 [get_nets [list {NPU/S_AWSIZE[0]} {NPU/S_AWSIZE[1]} {NPU/S_AWSIZE[2]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe20]
set_property port_width 2 [get_debug_ports u_ila_0/probe20]
connect_debug_port u_ila_0/probe20 [get_nets [list {NPU/S_AWBURST[0]} {NPU/S_AWBURST[1]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe21]
set_property port_width 32 [get_debug_ports u_ila_0/probe21]
connect_debug_port u_ila_0/probe21 [get_nets [list {NPU/S_WDATA[0]} {NPU/S_WDATA[1]} {NPU/S_WDATA[2]} {NPU/S_WDATA[3]} {NPU/S_WDATA[4]} {NPU/S_WDATA[5]} {NPU/S_WDATA[6]} {NPU/S_WDATA[7]} {NPU/S_WDATA[8]} {NPU/S_WDATA[9]} {NPU/S_WDATA[10]} {NPU/S_WDATA[11]} {NPU/S_WDATA[12]} {NPU/S_WDATA[13]} {NPU/S_WDATA[14]} {NPU/S_WDATA[15]} {NPU/S_WDATA[16]} {NPU/S_WDATA[17]} {NPU/S_WDATA[18]} {NPU/S_WDATA[19]} {NPU/S_WDATA[20]} {NPU/S_WDATA[21]} {NPU/S_WDATA[22]} {NPU/S_WDATA[23]} {NPU/S_WDATA[24]} {NPU/S_WDATA[25]} {NPU/S_WDATA[26]} {NPU/S_WDATA[27]} {NPU/S_WDATA[28]} {NPU/S_WDATA[29]} {NPU/S_WDATA[30]} {NPU/S_WDATA[31]}]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe22]
set_property port_width 1 [get_debug_ports u_ila_0/probe22]
connect_debug_port u_ila_0/probe22 [get_nets [list NPU/M_ARREADY]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe23]
set_property port_width 1 [get_debug_ports u_ila_0/probe23]
connect_debug_port u_ila_0/probe23 [get_nets [list NPU/M_ARVALID]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe24]
set_property port_width 1 [get_debug_ports u_ila_0/probe24]
connect_debug_port u_ila_0/probe24 [get_nets [list NPU/M_AWREADY]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe25]
set_property port_width 1 [get_debug_ports u_ila_0/probe25]
connect_debug_port u_ila_0/probe25 [get_nets [list NPU/M_AWVALID]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe26]
set_property port_width 1 [get_debug_ports u_ila_0/probe26]
connect_debug_port u_ila_0/probe26 [get_nets [list NPU/M_BREADY]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe27]
set_property port_width 1 [get_debug_ports u_ila_0/probe27]
connect_debug_port u_ila_0/probe27 [get_nets [list NPU/M_BVALID]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe28]
set_property port_width 1 [get_debug_ports u_ila_0/probe28]
connect_debug_port u_ila_0/probe28 [get_nets [list NPU/M_RREADY]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe29]
set_property port_width 1 [get_debug_ports u_ila_0/probe29]
connect_debug_port u_ila_0/probe29 [get_nets [list NPU/M_RVALID]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe30]
set_property port_width 1 [get_debug_ports u_ila_0/probe30]
connect_debug_port u_ila_0/probe30 [get_nets [list NPU/M_WLAST]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe31]
set_property port_width 1 [get_debug_ports u_ila_0/probe31]
connect_debug_port u_ila_0/probe31 [get_nets [list NPU/M_WREADY]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe32]
set_property port_width 1 [get_debug_ports u_ila_0/probe32]
connect_debug_port u_ila_0/probe32 [get_nets [list NPU/M_WVALID]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe33]
set_property port_width 1 [get_debug_ports u_ila_0/probe33]
connect_debug_port u_ila_0/probe33 [get_nets [list NPU/S_ARREADY]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe34]
set_property port_width 1 [get_debug_ports u_ila_0/probe34]
connect_debug_port u_ila_0/probe34 [get_nets [list NPU/S_ARVALID]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe35]
set_property port_width 1 [get_debug_ports u_ila_0/probe35]
connect_debug_port u_ila_0/probe35 [get_nets [list NPU/S_AWREADY]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe36]
set_property port_width 1 [get_debug_ports u_ila_0/probe36]
connect_debug_port u_ila_0/probe36 [get_nets [list NPU/S_AWVALID]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe37]
set_property port_width 1 [get_debug_ports u_ila_0/probe37]
connect_debug_port u_ila_0/probe37 [get_nets [list NPU/S_BREADY]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe38]
set_property port_width 1 [get_debug_ports u_ila_0/probe38]
connect_debug_port u_ila_0/probe38 [get_nets [list NPU/S_BVALID]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe39]
set_property port_width 1 [get_debug_ports u_ila_0/probe39]
connect_debug_port u_ila_0/probe39 [get_nets [list NPU/S_RLAST]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe40]
set_property port_width 1 [get_debug_ports u_ila_0/probe40]
connect_debug_port u_ila_0/probe40 [get_nets [list NPU/S_RREADY]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe41]
set_property port_width 1 [get_debug_ports u_ila_0/probe41]
connect_debug_port u_ila_0/probe41 [get_nets [list NPU/S_RVALID]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe42]
set_property port_width 1 [get_debug_ports u_ila_0/probe42]
connect_debug_port u_ila_0/probe42 [get_nets [list NPU/S_WLAST]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe43]
set_property port_width 1 [get_debug_ports u_ila_0/probe43]
connect_debug_port u_ila_0/probe43 [get_nets [list NPU/S_WREADY]]
create_debug_port u_ila_0 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_0/probe44]
set_property port_width 1 [get_debug_ports u_ila_0/probe44]
connect_debug_port u_ila_0/probe44 [get_nets [list NPU/S_WVALID]]
create_debug_core u_ila_1 ila
set_property ALL_PROBE_SAME_MU true [get_debug_cores u_ila_1]
set_property ALL_PROBE_SAME_MU_CNT 4 [get_debug_cores u_ila_1]
set_property C_ADV_TRIGGER true [get_debug_cores u_ila_1]
set_property C_DATA_DEPTH 4096 [get_debug_cores u_ila_1]
set_property C_EN_STRG_QUAL true [get_debug_cores u_ila_1]
set_property C_INPUT_PIPE_STAGES 0 [get_debug_cores u_ila_1]
set_property C_TRIGIN_EN false [get_debug_cores u_ila_1]
set_property C_TRIGOUT_EN false [get_debug_cores u_ila_1]
set_property port_width 1 [get_debug_ports u_ila_1/clk]
connect_debug_port u_ila_1/clk [get_nets [list PS/inst/FCLK_CLK3]]
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe0]
set_property port_width 64 [get_debug_ports u_ila_1/probe0]
connect_debug_port u_ila_1/probe0 [get_nets [list {PS/S_AXI_HP1_RDATA[0]} {PS/S_AXI_HP1_RDATA[1]} {PS/S_AXI_HP1_RDATA[2]} {PS/S_AXI_HP1_RDATA[3]} {PS/S_AXI_HP1_RDATA[4]} {PS/S_AXI_HP1_RDATA[5]} {PS/S_AXI_HP1_RDATA[6]} {PS/S_AXI_HP1_RDATA[7]} {PS/S_AXI_HP1_RDATA[8]} {PS/S_AXI_HP1_RDATA[9]} {PS/S_AXI_HP1_RDATA[10]} {PS/S_AXI_HP1_RDATA[11]} {PS/S_AXI_HP1_RDATA[12]} {PS/S_AXI_HP1_RDATA[13]} {PS/S_AXI_HP1_RDATA[14]} {PS/S_AXI_HP1_RDATA[15]} {PS/S_AXI_HP1_RDATA[16]} {PS/S_AXI_HP1_RDATA[17]} {PS/S_AXI_HP1_RDATA[18]} {PS/S_AXI_HP1_RDATA[19]} {PS/S_AXI_HP1_RDATA[20]} {PS/S_AXI_HP1_RDATA[21]} {PS/S_AXI_HP1_RDATA[22]} {PS/S_AXI_HP1_RDATA[23]} {PS/S_AXI_HP1_RDATA[24]} {PS/S_AXI_HP1_RDATA[25]} {PS/S_AXI_HP1_RDATA[26]} {PS/S_AXI_HP1_RDATA[27]} {PS/S_AXI_HP1_RDATA[28]} {PS/S_AXI_HP1_RDATA[29]} {PS/S_AXI_HP1_RDATA[30]} {PS/S_AXI_HP1_RDATA[31]} {PS/S_AXI_HP1_RDATA[32]} {PS/S_AXI_HP1_RDATA[33]} {PS/S_AXI_HP1_RDATA[34]} {PS/S_AXI_HP1_RDATA[35]} {PS/S_AXI_HP1_RDATA[36]} {PS/S_AXI_HP1_RDATA[37]} {PS/S_AXI_HP1_RDATA[38]} {PS/S_AXI_HP1_RDATA[39]} {PS/S_AXI_HP1_RDATA[40]} {PS/S_AXI_HP1_RDATA[41]} {PS/S_AXI_HP1_RDATA[42]} {PS/S_AXI_HP1_RDATA[43]} {PS/S_AXI_HP1_RDATA[44]} {PS/S_AXI_HP1_RDATA[45]} {PS/S_AXI_HP1_RDATA[46]} {PS/S_AXI_HP1_RDATA[47]} {PS/S_AXI_HP1_RDATA[48]} {PS/S_AXI_HP1_RDATA[49]} {PS/S_AXI_HP1_RDATA[50]} {PS/S_AXI_HP1_RDATA[51]} {PS/S_AXI_HP1_RDATA[52]} {PS/S_AXI_HP1_RDATA[53]} {PS/S_AXI_HP1_RDATA[54]} {PS/S_AXI_HP1_RDATA[55]} {PS/S_AXI_HP1_RDATA[56]} {PS/S_AXI_HP1_RDATA[57]} {PS/S_AXI_HP1_RDATA[58]} {PS/S_AXI_HP1_RDATA[59]} {PS/S_AXI_HP1_RDATA[60]} {PS/S_AXI_HP1_RDATA[61]} {PS/S_AXI_HP1_RDATA[62]} {PS/S_AXI_HP1_RDATA[63]}]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe1]
set_property port_width 32 [get_debug_ports u_ila_1/probe1]
connect_debug_port u_ila_1/probe1 [get_nets [list {PS/S_AXI_HP0_ARADDR[0]} {PS/S_AXI_HP0_ARADDR[1]} {PS/S_AXI_HP0_ARADDR[2]} {PS/S_AXI_HP0_ARADDR[3]} {PS/S_AXI_HP0_ARADDR[4]} {PS/S_AXI_HP0_ARADDR[5]} {PS/S_AXI_HP0_ARADDR[6]} {PS/S_AXI_HP0_ARADDR[7]} {PS/S_AXI_HP0_ARADDR[8]} {PS/S_AXI_HP0_ARADDR[9]} {PS/S_AXI_HP0_ARADDR[10]} {PS/S_AXI_HP0_ARADDR[11]} {PS/S_AXI_HP0_ARADDR[12]} {PS/S_AXI_HP0_ARADDR[13]} {PS/S_AXI_HP0_ARADDR[14]} {PS/S_AXI_HP0_ARADDR[15]} {PS/S_AXI_HP0_ARADDR[16]} {PS/S_AXI_HP0_ARADDR[17]} {PS/S_AXI_HP0_ARADDR[18]} {PS/S_AXI_HP0_ARADDR[19]} {PS/S_AXI_HP0_ARADDR[20]} {PS/S_AXI_HP0_ARADDR[21]} {PS/S_AXI_HP0_ARADDR[22]} {PS/S_AXI_HP0_ARADDR[23]} {PS/S_AXI_HP0_ARADDR[24]} {PS/S_AXI_HP0_ARADDR[25]} {PS/S_AXI_HP0_ARADDR[26]} {PS/S_AXI_HP0_ARADDR[27]} {PS/S_AXI_HP0_ARADDR[28]} {PS/S_AXI_HP0_ARADDR[29]} {PS/S_AXI_HP0_ARADDR[30]} {PS/S_AXI_HP0_ARADDR[31]}]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe2]
set_property port_width 32 [get_debug_ports u_ila_1/probe2]
connect_debug_port u_ila_1/probe2 [get_nets [list {PS/S_AXI_HP0_AWADDR[0]} {PS/S_AXI_HP0_AWADDR[1]} {PS/S_AXI_HP0_AWADDR[2]} {PS/S_AXI_HP0_AWADDR[3]} {PS/S_AXI_HP0_AWADDR[4]} {PS/S_AXI_HP0_AWADDR[5]} {PS/S_AXI_HP0_AWADDR[6]} {PS/S_AXI_HP0_AWADDR[7]} {PS/S_AXI_HP0_AWADDR[8]} {PS/S_AXI_HP0_AWADDR[9]} {PS/S_AXI_HP0_AWADDR[10]} {PS/S_AXI_HP0_AWADDR[11]} {PS/S_AXI_HP0_AWADDR[12]} {PS/S_AXI_HP0_AWADDR[13]} {PS/S_AXI_HP0_AWADDR[14]} {PS/S_AXI_HP0_AWADDR[15]} {PS/S_AXI_HP0_AWADDR[16]} {PS/S_AXI_HP0_AWADDR[17]} {PS/S_AXI_HP0_AWADDR[18]} {PS/S_AXI_HP0_AWADDR[19]} {PS/S_AXI_HP0_AWADDR[20]} {PS/S_AXI_HP0_AWADDR[21]} {PS/S_AXI_HP0_AWADDR[22]} {PS/S_AXI_HP0_AWADDR[23]} {PS/S_AXI_HP0_AWADDR[24]} {PS/S_AXI_HP0_AWADDR[25]} {PS/S_AXI_HP0_AWADDR[26]} {PS/S_AXI_HP0_AWADDR[27]} {PS/S_AXI_HP0_AWADDR[28]} {PS/S_AXI_HP0_AWADDR[29]} {PS/S_AXI_HP0_AWADDR[30]} {PS/S_AXI_HP0_AWADDR[31]}]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe3]
set_property port_width 2 [get_debug_ports u_ila_1/probe3]
connect_debug_port u_ila_1/probe3 [get_nets [list {PS/S_AXI_HP0_ARBURST[0]} {PS/S_AXI_HP0_ARBURST[1]}]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe4]
set_property port_width 64 [get_debug_ports u_ila_1/probe4]
connect_debug_port u_ila_1/probe4 [get_nets [list {PS/S_AXI_HP0_WDATA[0]} {PS/S_AXI_HP0_WDATA[1]} {PS/S_AXI_HP0_WDATA[2]} {PS/S_AXI_HP0_WDATA[3]} {PS/S_AXI_HP0_WDATA[4]} {PS/S_AXI_HP0_WDATA[5]} {PS/S_AXI_HP0_WDATA[6]} {PS/S_AXI_HP0_WDATA[7]} {PS/S_AXI_HP0_WDATA[8]} {PS/S_AXI_HP0_WDATA[9]} {PS/S_AXI_HP0_WDATA[10]} {PS/S_AXI_HP0_WDATA[11]} {PS/S_AXI_HP0_WDATA[12]} {PS/S_AXI_HP0_WDATA[13]} {PS/S_AXI_HP0_WDATA[14]} {PS/S_AXI_HP0_WDATA[15]} {PS/S_AXI_HP0_WDATA[16]} {PS/S_AXI_HP0_WDATA[17]} {PS/S_AXI_HP0_WDATA[18]} {PS/S_AXI_HP0_WDATA[19]} {PS/S_AXI_HP0_WDATA[20]} {PS/S_AXI_HP0_WDATA[21]} {PS/S_AXI_HP0_WDATA[22]} {PS/S_AXI_HP0_WDATA[23]} {PS/S_AXI_HP0_WDATA[24]} {PS/S_AXI_HP0_WDATA[25]} {PS/S_AXI_HP0_WDATA[26]} {PS/S_AXI_HP0_WDATA[27]} {PS/S_AXI_HP0_WDATA[28]} {PS/S_AXI_HP0_WDATA[29]} {PS/S_AXI_HP0_WDATA[30]} {PS/S_AXI_HP0_WDATA[31]} {PS/S_AXI_HP0_WDATA[32]} {PS/S_AXI_HP0_WDATA[33]} {PS/S_AXI_HP0_WDATA[34]} {PS/S_AXI_HP0_WDATA[35]} {PS/S_AXI_HP0_WDATA[36]} {PS/S_AXI_HP0_WDATA[37]} {PS/S_AXI_HP0_WDATA[38]} {PS/S_AXI_HP0_WDATA[39]} {PS/S_AXI_HP0_WDATA[40]} {PS/S_AXI_HP0_WDATA[41]} {PS/S_AXI_HP0_WDATA[42]} {PS/S_AXI_HP0_WDATA[43]} {PS/S_AXI_HP0_WDATA[44]} {PS/S_AXI_HP0_WDATA[45]} {PS/S_AXI_HP0_WDATA[46]} {PS/S_AXI_HP0_WDATA[47]} {PS/S_AXI_HP0_WDATA[48]} {PS/S_AXI_HP0_WDATA[49]} {PS/S_AXI_HP0_WDATA[50]} {PS/S_AXI_HP0_WDATA[51]} {PS/S_AXI_HP0_WDATA[52]} {PS/S_AXI_HP0_WDATA[53]} {PS/S_AXI_HP0_WDATA[54]} {PS/S_AXI_HP0_WDATA[55]} {PS/S_AXI_HP0_WDATA[56]} {PS/S_AXI_HP0_WDATA[57]} {PS/S_AXI_HP0_WDATA[58]} {PS/S_AXI_HP0_WDATA[59]} {PS/S_AXI_HP0_WDATA[60]} {PS/S_AXI_HP0_WDATA[61]} {PS/S_AXI_HP0_WDATA[62]} {PS/S_AXI_HP0_WDATA[63]}]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe5]
set_property port_width 3 [get_debug_ports u_ila_1/probe5]
connect_debug_port u_ila_1/probe5 [get_nets [list {PS/S_AXI_HP0_ARSIZE[0]} {PS/S_AXI_HP0_ARSIZE[1]} {PS/S_AXI_HP0_ARSIZE[2]}]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe6]
set_property port_width 32 [get_debug_ports u_ila_1/probe6]
connect_debug_port u_ila_1/probe6 [get_nets [list {PS/S_AXI_HP1_AWADDR[0]} {PS/S_AXI_HP1_AWADDR[1]} {PS/S_AXI_HP1_AWADDR[2]} {PS/S_AXI_HP1_AWADDR[3]} {PS/S_AXI_HP1_AWADDR[4]} {PS/S_AXI_HP1_AWADDR[5]} {PS/S_AXI_HP1_AWADDR[6]} {PS/S_AXI_HP1_AWADDR[7]} {PS/S_AXI_HP1_AWADDR[8]} {PS/S_AXI_HP1_AWADDR[9]} {PS/S_AXI_HP1_AWADDR[10]} {PS/S_AXI_HP1_AWADDR[11]} {PS/S_AXI_HP1_AWADDR[12]} {PS/S_AXI_HP1_AWADDR[13]} {PS/S_AXI_HP1_AWADDR[14]} {PS/S_AXI_HP1_AWADDR[15]} {PS/S_AXI_HP1_AWADDR[16]} {PS/S_AXI_HP1_AWADDR[17]} {PS/S_AXI_HP1_AWADDR[18]} {PS/S_AXI_HP1_AWADDR[19]} {PS/S_AXI_HP1_AWADDR[20]} {PS/S_AXI_HP1_AWADDR[21]} {PS/S_AXI_HP1_AWADDR[22]} {PS/S_AXI_HP1_AWADDR[23]} {PS/S_AXI_HP1_AWADDR[24]} {PS/S_AXI_HP1_AWADDR[25]} {PS/S_AXI_HP1_AWADDR[26]} {PS/S_AXI_HP1_AWADDR[27]} {PS/S_AXI_HP1_AWADDR[28]} {PS/S_AXI_HP1_AWADDR[29]} {PS/S_AXI_HP1_AWADDR[30]} {PS/S_AXI_HP1_AWADDR[31]}]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe7]
set_property port_width 3 [get_debug_ports u_ila_1/probe7]
connect_debug_port u_ila_1/probe7 [get_nets [list {PS/S_AXI_HP0_AWSIZE[0]} {PS/S_AXI_HP0_AWSIZE[1]} {PS/S_AXI_HP0_AWSIZE[2]}]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe8]
set_property port_width 2 [get_debug_ports u_ila_1/probe8]
connect_debug_port u_ila_1/probe8 [get_nets [list {PS/S_AXI_HP0_AWBURST[0]} {PS/S_AXI_HP0_AWBURST[1]}]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe9]
set_property port_width 4 [get_debug_ports u_ila_1/probe9]
connect_debug_port u_ila_1/probe9 [get_nets [list {PS/S_AXI_HP0_ARLEN[0]} {PS/S_AXI_HP0_ARLEN[1]} {PS/S_AXI_HP0_ARLEN[2]} {PS/S_AXI_HP0_ARLEN[3]}]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe10]
set_property port_width 64 [get_debug_ports u_ila_1/probe10]
connect_debug_port u_ila_1/probe10 [get_nets [list {PS/S_AXI_HP0_RDATA[0]} {PS/S_AXI_HP0_RDATA[1]} {PS/S_AXI_HP0_RDATA[2]} {PS/S_AXI_HP0_RDATA[3]} {PS/S_AXI_HP0_RDATA[4]} {PS/S_AXI_HP0_RDATA[5]} {PS/S_AXI_HP0_RDATA[6]} {PS/S_AXI_HP0_RDATA[7]} {PS/S_AXI_HP0_RDATA[8]} {PS/S_AXI_HP0_RDATA[9]} {PS/S_AXI_HP0_RDATA[10]} {PS/S_AXI_HP0_RDATA[11]} {PS/S_AXI_HP0_RDATA[12]} {PS/S_AXI_HP0_RDATA[13]} {PS/S_AXI_HP0_RDATA[14]} {PS/S_AXI_HP0_RDATA[15]} {PS/S_AXI_HP0_RDATA[16]} {PS/S_AXI_HP0_RDATA[17]} {PS/S_AXI_HP0_RDATA[18]} {PS/S_AXI_HP0_RDATA[19]} {PS/S_AXI_HP0_RDATA[20]} {PS/S_AXI_HP0_RDATA[21]} {PS/S_AXI_HP0_RDATA[22]} {PS/S_AXI_HP0_RDATA[23]} {PS/S_AXI_HP0_RDATA[24]} {PS/S_AXI_HP0_RDATA[25]} {PS/S_AXI_HP0_RDATA[26]} {PS/S_AXI_HP0_RDATA[27]} {PS/S_AXI_HP0_RDATA[28]} {PS/S_AXI_HP0_RDATA[29]} {PS/S_AXI_HP0_RDATA[30]} {PS/S_AXI_HP0_RDATA[31]} {PS/S_AXI_HP0_RDATA[32]} {PS/S_AXI_HP0_RDATA[33]} {PS/S_AXI_HP0_RDATA[34]} {PS/S_AXI_HP0_RDATA[35]} {PS/S_AXI_HP0_RDATA[36]} {PS/S_AXI_HP0_RDATA[37]} {PS/S_AXI_HP0_RDATA[38]} {PS/S_AXI_HP0_RDATA[39]} {PS/S_AXI_HP0_RDATA[40]} {PS/S_AXI_HP0_RDATA[41]} {PS/S_AXI_HP0_RDATA[42]} {PS/S_AXI_HP0_RDATA[43]} {PS/S_AXI_HP0_RDATA[44]} {PS/S_AXI_HP0_RDATA[45]} {PS/S_AXI_HP0_RDATA[46]} {PS/S_AXI_HP0_RDATA[47]} {PS/S_AXI_HP0_RDATA[48]} {PS/S_AXI_HP0_RDATA[49]} {PS/S_AXI_HP0_RDATA[50]} {PS/S_AXI_HP0_RDATA[51]} {PS/S_AXI_HP0_RDATA[52]} {PS/S_AXI_HP0_RDATA[53]} {PS/S_AXI_HP0_RDATA[54]} {PS/S_AXI_HP0_RDATA[55]} {PS/S_AXI_HP0_RDATA[56]} {PS/S_AXI_HP0_RDATA[57]} {PS/S_AXI_HP0_RDATA[58]} {PS/S_AXI_HP0_RDATA[59]} {PS/S_AXI_HP0_RDATA[60]} {PS/S_AXI_HP0_RDATA[61]} {PS/S_AXI_HP0_RDATA[62]} {PS/S_AXI_HP0_RDATA[63]}]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe11]
set_property port_width 4 [get_debug_ports u_ila_1/probe11]
connect_debug_port u_ila_1/probe11 [get_nets [list {PS/S_AXI_HP0_AWLEN[0]} {PS/S_AXI_HP0_AWLEN[1]} {PS/S_AXI_HP0_AWLEN[2]} {PS/S_AXI_HP0_AWLEN[3]}]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe12]
set_property port_width 4 [get_debug_ports u_ila_1/probe12]
connect_debug_port u_ila_1/probe12 [get_nets [list {PS/S_AXI_HP1_AWLEN[0]} {PS/S_AXI_HP1_AWLEN[1]} {PS/S_AXI_HP1_AWLEN[2]} {PS/S_AXI_HP1_AWLEN[3]}]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe13]
set_property port_width 2 [get_debug_ports u_ila_1/probe13]
connect_debug_port u_ila_1/probe13 [get_nets [list {PS/S_AXI_HP1_BRESP[0]} {PS/S_AXI_HP1_BRESP[1]}]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe14]
set_property port_width 32 [get_debug_ports u_ila_1/probe14]
connect_debug_port u_ila_1/probe14 [get_nets [list {PS/S_AXI_HP1_ARADDR[0]} {PS/S_AXI_HP1_ARADDR[1]} {PS/S_AXI_HP1_ARADDR[2]} {PS/S_AXI_HP1_ARADDR[3]} {PS/S_AXI_HP1_ARADDR[4]} {PS/S_AXI_HP1_ARADDR[5]} {PS/S_AXI_HP1_ARADDR[6]} {PS/S_AXI_HP1_ARADDR[7]} {PS/S_AXI_HP1_ARADDR[8]} {PS/S_AXI_HP1_ARADDR[9]} {PS/S_AXI_HP1_ARADDR[10]} {PS/S_AXI_HP1_ARADDR[11]} {PS/S_AXI_HP1_ARADDR[12]} {PS/S_AXI_HP1_ARADDR[13]} {PS/S_AXI_HP1_ARADDR[14]} {PS/S_AXI_HP1_ARADDR[15]} {PS/S_AXI_HP1_ARADDR[16]} {PS/S_AXI_HP1_ARADDR[17]} {PS/S_AXI_HP1_ARADDR[18]} {PS/S_AXI_HP1_ARADDR[19]} {PS/S_AXI_HP1_ARADDR[20]} {PS/S_AXI_HP1_ARADDR[21]} {PS/S_AXI_HP1_ARADDR[22]} {PS/S_AXI_HP1_ARADDR[23]} {PS/S_AXI_HP1_ARADDR[24]} {PS/S_AXI_HP1_ARADDR[25]} {PS/S_AXI_HP1_ARADDR[26]} {PS/S_AXI_HP1_ARADDR[27]} {PS/S_AXI_HP1_ARADDR[28]} {PS/S_AXI_HP1_ARADDR[29]} {PS/S_AXI_HP1_ARADDR[30]} {PS/S_AXI_HP1_ARADDR[31]}]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe15]
set_property port_width 64 [get_debug_ports u_ila_1/probe15]
connect_debug_port u_ila_1/probe15 [get_nets [list {PS/S_AXI_HP1_WDATA[0]} {PS/S_AXI_HP1_WDATA[1]} {PS/S_AXI_HP1_WDATA[2]} {PS/S_AXI_HP1_WDATA[3]} {PS/S_AXI_HP1_WDATA[4]} {PS/S_AXI_HP1_WDATA[5]} {PS/S_AXI_HP1_WDATA[6]} {PS/S_AXI_HP1_WDATA[7]} {PS/S_AXI_HP1_WDATA[8]} {PS/S_AXI_HP1_WDATA[9]} {PS/S_AXI_HP1_WDATA[10]} {PS/S_AXI_HP1_WDATA[11]} {PS/S_AXI_HP1_WDATA[12]} {PS/S_AXI_HP1_WDATA[13]} {PS/S_AXI_HP1_WDATA[14]} {PS/S_AXI_HP1_WDATA[15]} {PS/S_AXI_HP1_WDATA[16]} {PS/S_AXI_HP1_WDATA[17]} {PS/S_AXI_HP1_WDATA[18]} {PS/S_AXI_HP1_WDATA[19]} {PS/S_AXI_HP1_WDATA[20]} {PS/S_AXI_HP1_WDATA[21]} {PS/S_AXI_HP1_WDATA[22]} {PS/S_AXI_HP1_WDATA[23]} {PS/S_AXI_HP1_WDATA[24]} {PS/S_AXI_HP1_WDATA[25]} {PS/S_AXI_HP1_WDATA[26]} {PS/S_AXI_HP1_WDATA[27]} {PS/S_AXI_HP1_WDATA[28]} {PS/S_AXI_HP1_WDATA[29]} {PS/S_AXI_HP1_WDATA[30]} {PS/S_AXI_HP1_WDATA[31]} {PS/S_AXI_HP1_WDATA[32]} {PS/S_AXI_HP1_WDATA[33]} {PS/S_AXI_HP1_WDATA[34]} {PS/S_AXI_HP1_WDATA[35]} {PS/S_AXI_HP1_WDATA[36]} {PS/S_AXI_HP1_WDATA[37]} {PS/S_AXI_HP1_WDATA[38]} {PS/S_AXI_HP1_WDATA[39]} {PS/S_AXI_HP1_WDATA[40]} {PS/S_AXI_HP1_WDATA[41]} {PS/S_AXI_HP1_WDATA[42]} {PS/S_AXI_HP1_WDATA[43]} {PS/S_AXI_HP1_WDATA[44]} {PS/S_AXI_HP1_WDATA[45]} {PS/S_AXI_HP1_WDATA[46]} {PS/S_AXI_HP1_WDATA[47]} {PS/S_AXI_HP1_WDATA[48]} {PS/S_AXI_HP1_WDATA[49]} {PS/S_AXI_HP1_WDATA[50]} {PS/S_AXI_HP1_WDATA[51]} {PS/S_AXI_HP1_WDATA[52]} {PS/S_AXI_HP1_WDATA[53]} {PS/S_AXI_HP1_WDATA[54]} {PS/S_AXI_HP1_WDATA[55]} {PS/S_AXI_HP1_WDATA[56]} {PS/S_AXI_HP1_WDATA[57]} {PS/S_AXI_HP1_WDATA[58]} {PS/S_AXI_HP1_WDATA[59]} {PS/S_AXI_HP1_WDATA[60]} {PS/S_AXI_HP1_WDATA[61]} {PS/S_AXI_HP1_WDATA[62]} {PS/S_AXI_HP1_WDATA[63]}]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe16]
set_property port_width 2 [get_debug_ports u_ila_1/probe16]
connect_debug_port u_ila_1/probe16 [get_nets [list {PS/S_AXI_HP1_RRESP[0]} {PS/S_AXI_HP1_RRESP[1]}]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe17]
set_property port_width 1 [get_debug_ports u_ila_1/probe17]
connect_debug_port u_ila_1/probe17 [get_nets [list PS/S_AXI_HP0_ARREADY]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe18]
set_property port_width 1 [get_debug_ports u_ila_1/probe18]
connect_debug_port u_ila_1/probe18 [get_nets [list PS/S_AXI_HP0_ARVALID]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe19]
set_property port_width 1 [get_debug_ports u_ila_1/probe19]
connect_debug_port u_ila_1/probe19 [get_nets [list PS/S_AXI_HP0_AWREADY]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe20]
set_property port_width 1 [get_debug_ports u_ila_1/probe20]
connect_debug_port u_ila_1/probe20 [get_nets [list PS/S_AXI_HP0_AWVALID]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe21]
set_property port_width 1 [get_debug_ports u_ila_1/probe21]
connect_debug_port u_ila_1/probe21 [get_nets [list PS/S_AXI_HP0_BREADY]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe22]
set_property port_width 1 [get_debug_ports u_ila_1/probe22]
connect_debug_port u_ila_1/probe22 [get_nets [list PS/S_AXI_HP0_BVALID]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe23]
set_property port_width 1 [get_debug_ports u_ila_1/probe23]
connect_debug_port u_ila_1/probe23 [get_nets [list PS/S_AXI_HP0_RLAST]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe24]
set_property port_width 1 [get_debug_ports u_ila_1/probe24]
connect_debug_port u_ila_1/probe24 [get_nets [list PS/S_AXI_HP0_RREADY]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe25]
set_property port_width 1 [get_debug_ports u_ila_1/probe25]
connect_debug_port u_ila_1/probe25 [get_nets [list PS/S_AXI_HP0_RVALID]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe26]
set_property port_width 1 [get_debug_ports u_ila_1/probe26]
connect_debug_port u_ila_1/probe26 [get_nets [list PS/S_AXI_HP0_WLAST]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe27]
set_property port_width 1 [get_debug_ports u_ila_1/probe27]
connect_debug_port u_ila_1/probe27 [get_nets [list PS/S_AXI_HP0_WREADY]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe28]
set_property port_width 1 [get_debug_ports u_ila_1/probe28]
connect_debug_port u_ila_1/probe28 [get_nets [list PS/S_AXI_HP0_WVALID]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe29]
set_property port_width 1 [get_debug_ports u_ila_1/probe29]
connect_debug_port u_ila_1/probe29 [get_nets [list PS/S_AXI_HP1_ARREADY]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe30]
set_property port_width 1 [get_debug_ports u_ila_1/probe30]
connect_debug_port u_ila_1/probe30 [get_nets [list PS/S_AXI_HP1_ARVALID]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe31]
set_property port_width 1 [get_debug_ports u_ila_1/probe31]
connect_debug_port u_ila_1/probe31 [get_nets [list PS/S_AXI_HP1_AWREADY]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe32]
set_property port_width 1 [get_debug_ports u_ila_1/probe32]
connect_debug_port u_ila_1/probe32 [get_nets [list PS/S_AXI_HP1_AWVALID]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe33]
set_property port_width 1 [get_debug_ports u_ila_1/probe33]
connect_debug_port u_ila_1/probe33 [get_nets [list PS/S_AXI_HP1_BREADY]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe34]
set_property port_width 1 [get_debug_ports u_ila_1/probe34]
connect_debug_port u_ila_1/probe34 [get_nets [list PS/S_AXI_HP1_BVALID]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe35]
set_property port_width 1 [get_debug_ports u_ila_1/probe35]
connect_debug_port u_ila_1/probe35 [get_nets [list PS/S_AXI_HP1_RLAST]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe36]
set_property port_width 1 [get_debug_ports u_ila_1/probe36]
connect_debug_port u_ila_1/probe36 [get_nets [list PS/S_AXI_HP1_RREADY]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe37]
set_property port_width 1 [get_debug_ports u_ila_1/probe37]
connect_debug_port u_ila_1/probe37 [get_nets [list PS/S_AXI_HP1_RVALID]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe38]
set_property port_width 1 [get_debug_ports u_ila_1/probe38]
connect_debug_port u_ila_1/probe38 [get_nets [list PS/S_AXI_HP1_WLAST]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe39]
set_property port_width 1 [get_debug_ports u_ila_1/probe39]
connect_debug_port u_ila_1/probe39 [get_nets [list PS/S_AXI_HP1_WREADY]]
create_debug_port u_ila_1 probe
set_property PROBE_TYPE DATA_AND_TRIGGER [get_debug_ports u_ila_1/probe40]
set_property port_width 1 [get_debug_ports u_ila_1/probe40]
connect_debug_port u_ila_1/probe40 [get_nets [list PS/S_AXI_HP1_WVALID]]
set_property C_CLK_INPUT_FREQ_HZ 300000000 [get_debug_cores dbg_hub]
set_property C_ENABLE_CLK_DIVIDER false [get_debug_cores dbg_hub]
set_property C_USER_SCAN_CHAIN 1 [get_debug_cores dbg_hub]
connect_debug_port dbg_hub/clk [get_nets PS_FCLK_CLK3]
