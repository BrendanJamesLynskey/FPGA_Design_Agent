## design.xdc: pins from the board's master XDC; do not edit pin numbers.

set_property -dict { PACKAGE_PIN C3   IOSTANDARD LVCMOS18 } [get_ports { clk }];  # clk_25
create_clock -add -name sys_clk_pin -period 40.00 -waveform {0 20} [get_ports { clk }];
set_property -dict { PACKAGE_PIN Y5   } [get_ports { gt_refclk_n }];  # sfp_mgt_refclk_n (dedicated transceiver pin)
set_property -dict { PACKAGE_PIN Y6   } [get_ports { gt_refclk_p }];  # sfp_mgt_refclk_p (dedicated transceiver pin)
set_property -dict { PACKAGE_PIN F8   IOSTANDARD LVCMOS18 } [get_ports { led[0] }];  # led[0]
set_property -dict { PACKAGE_PIN E8   IOSTANDARD LVCMOS18 } [get_ports { led[1] }];  # led[1]
set_property -dict { PACKAGE_PIN Y10  IOSTANDARD LVCMOS33 } [get_ports { sfp_tx_disable }];  # sfp_tx_disable

# Clock B: SFP+ MGTREFCLK0 is 156.25 MHz (6.4 ns); the board file gives no clock for it.
create_clock -name gt_refclk -period 6.400 [get_ports { gt_refclk_p }]

# Glitch-free mux output: each input is named at the mux output by a generated clock
# (divide_by 1, -add so both share the output pin), and the two are physically exclusive:
# only one drives the muxed domain at a time.
create_generated_clock -name clk_mux_a -divide_by 1 -add -master_clock [get_clocks sys_clk_pin] -source [get_pins { u_core/u_clkmux/I0 }] [get_pins { u_core/u_clkmux/O }]
create_generated_clock -name clk_mux_b -divide_by 1 -add -master_clock [get_clocks gt_refclk] -source [get_pins { u_core/u_clkmux/I1 }] [get_pins { u_core/u_clkmux/O }]
set_clock_groups -physically_exclusive -group [get_clocks clk_mux_a] -group [get_clocks clk_mux_b]
