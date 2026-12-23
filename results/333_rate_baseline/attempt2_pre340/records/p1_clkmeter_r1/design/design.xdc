## design.xdc: pins and I/O standards are the board's (kr260 master XDC); names follow the top ports.

set_property -dict { PACKAGE_PIN C3   IOSTANDARD LVCMOS18 } [get_ports { c3_clk }];  # 25 MHz clock
set_property -dict { PACKAGE_PIN F8   IOSTANDARD LVCMOS18 } [get_ports { led[0] }];  # led[0]
set_property -dict { PACKAGE_PIN E8   IOSTANDARD LVCMOS18 } [get_ports { led[1] }];  # led[1]
set_property -dict { PACKAGE_PIN Y5   } [get_ports { ref_clk_n }];  # MGTREFCLK0 N (dedicated transceiver pin, quad 224)
set_property -dict { PACKAGE_PIN Y6   } [get_ports { ref_clk_p }];  # MGTREFCLK0 P (dedicated transceiver pin, quad 224)
set_property -dict { PACKAGE_PIN Y10  IOSTANDARD LVCMOS33 } [get_ports { sfp_tx_disable }];  # SFP+ tx disable

# 25 MHz C3 clock (40 ns), the measured clock
create_clock -name c3_clk_pin -period 40.000 [get_ports { c3_clk }];

# 156.25 MHz SFP+ GT reference clock (6.4 ns) on the MGTREFCLK0 pair, the ruler
create_clock -name ref_clk_pin -period 6.400 [get_ports { ref_clk_p }];

# The two clocks have no common source: asynchronous (every crossing is an xpm_cdc synchroniser)
set_clock_groups -asynchronous -group [get_clocks c3_clk_pin] -group [get_clocks ref_clk_pin];

# LEDs and SFP tx disable are slow human/static outputs registered in ref_clk: no meaningful
# output timing, so a zero output delay against ref_clk and a false path
set OUTS [get_ports { led[0] led[1] sfp_tx_disable }]
set_output_delay -clock [get_clocks ref_clk_pin] -max 0.0 $OUTS;
set_output_delay -clock [get_clocks ref_clk_pin] -min 0.0 $OUTS;
set_false_path -to $OUTS;
