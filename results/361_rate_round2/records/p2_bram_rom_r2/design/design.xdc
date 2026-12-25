## design.xdc: pins and I/O standards from the board's master XDC.
## led and sfp_tx_disable timing (placeholder delay, false path) is written by the flow (known_post.xdc).

set_property -dict { PACKAGE_PIN C3   IOSTANDARD LVCMOS18 } [get_ports { clk }];  # clk_25
create_clock -add -name sys_clk_pin -period 40.00 -waveform {0 20} [get_ports { clk }];
set_property -dict { PACKAGE_PIN F8   IOSTANDARD LVCMOS18 } [get_ports { led[0] }];  # led[0]
set_property -dict { PACKAGE_PIN E8   IOSTANDARD LVCMOS18 } [get_ports { led[1] }];  # led[1]
set_property -dict { PACKAGE_PIN Y10  IOSTANDARD LVCMOS33 } [get_ports { sfp_tx_disable }];  # sfp_tx_disable

# usr_cclk is the configuration clock of USR_ACCESSE2 (BUILD word); it has no common source with the
# 25 MHz board clock and the DATA output is a static value read long after configuration.
set_clock_groups -asynchronous -group [get_clocks usr_cclk] -group [get_clocks sys_clk_pin]
