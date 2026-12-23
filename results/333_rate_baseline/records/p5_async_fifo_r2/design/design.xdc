## design.xdc: pins and I/O standards from the board's master XDC (kr260-pins.xdc).

set_property -dict { PACKAGE_PIN C3   IOSTANDARD LVCMOS18 } [get_ports { clk_25 }];  # clk_25
create_clock -add -name sys_clk_pin -period 40.00 -waveform {0 20} [get_ports { clk_25 }];
set_property -dict { PACKAGE_PIN Y5   } [get_ports { gt_refclk_n }];  # sfp_mgt_refclk_n (dedicated transceiver pin, quad 224, no I/O standard)
set_property -dict { PACKAGE_PIN Y6   } [get_ports { gt_refclk_p }];  # sfp_mgt_refclk_p (dedicated transceiver pin, quad 224, no I/O standard)
set_property -dict { PACKAGE_PIN F8   IOSTANDARD LVCMOS18 } [get_ports { led[0] }];  # led[0]
set_property -dict { PACKAGE_PIN E8   IOSTANDARD LVCMOS18 } [get_ports { led[1] }];  # led[1]
set_property -dict { PACKAGE_PIN Y10  IOSTANDARD LVCMOS33 } [get_ports { sfp_tx_disable }];  # sfp_tx_disable

# Reader clock: SFP+ MGTREFCLK0 at 156.25 MHz (6.4 ns), enters through IBUFDS_GTE4
create_clock -add -name gt_refclk -period 6.400 -waveform {0 3.2} [get_ports { gt_refclk_p }];

# Every crossing between clk_25, gt_refclk and TCK is an XPM CDC macro (xpm_fifo_async, xpm_cdc_handshake,
# xpm_cdc_array_single, xpm_cdc_async_rst) with its own scoped set_max_delay -datapath_only; a clock group
# between clk_25 and gt_refclk would override those exceptions (HDL-CDC-01), so the flow writes the
# clk_25/gt_refclk max-delay and the clk_25/tck group itself.
# usr_cclk (USR_ACCESSE2 configuration clock, flow-defined) is a separate source; BUILD is a static word.
# This group separates it from the other two clocks only (clk_25 and gt_refclk share one group member
# list, so they are not separated from each other here), which clears TIMING-6/7.
set_clock_groups -asynchronous -name p5_usr_cclk -group [get_clocks usr_cclk] -group [get_clocks {sys_clk_pin gt_refclk}];
