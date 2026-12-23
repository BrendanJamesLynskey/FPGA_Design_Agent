## design.xdc: pins and I/O standards from the board's master XDC (kr260-pins.xdc); port clk_25 of the board is named clk_c3 here.

set_property -dict { PACKAGE_PIN C3   IOSTANDARD LVCMOS18 } [get_ports { clk_c3 }];  # clk_25
create_clock -add -name sys_clk_pin -period 40.00 -waveform {0 20} [get_ports { clk_c3 }];
set_property -dict { PACKAGE_PIN Y5   } [get_ports { clk_ref_n }];  # sfp_mgt_refclk_n (dedicated transceiver pin, quad 224, no I/O standard)
set_property -dict { PACKAGE_PIN Y6   } [get_ports { clk_ref_p }];  # sfp_mgt_refclk_p (dedicated transceiver pin, quad 224, no I/O standard)
set_property -dict { PACKAGE_PIN F8   IOSTANDARD LVCMOS18 } [get_ports { led[0] }];  # led[0]
set_property -dict { PACKAGE_PIN E8   IOSTANDARD LVCMOS18 } [get_ports { led[1] }];  # led[1]
set_property -dict { PACKAGE_PIN Y10  IOSTANDARD LVCMOS33 } [get_ports { sfp_tx_disable }];  # sfp_tx_disable

# 156.25 MHz GT reference clock (ruler and register-bus clock), 6.4 ns period.
create_clock -name clk_ref -period 6.400 [get_ports { clk_ref_p }];

# The two clocks have separate crystals and no common source. No set_clock_groups here: a clock
# group would override the Max Delay Datapath Only exception that xpm_cdc_handshake carries for the
# count bus (HDL-CDC-01). Every crossing goes through an XPM macro that brings its own exception.

# LEDs and sfp_tx_disable are slow static outputs (eye / laser-disable pin), no real timing
# relation to a clock: a zero output delay against each clock that can drive them (led[0] is a
# clk_c3 flop masked by a clk_ref flop, led[1] a clk_ref flop, sfp_tx_disable a constant).
set_output_delay -clock [get_clocks clk_ref] -max 0.0 [get_ports { led[1] led[0] sfp_tx_disable }];
set_output_delay -clock [get_clocks clk_ref] -min 0.0 [get_ports { led[1] led[0] sfp_tx_disable }];
set_output_delay -clock [get_clocks sys_clk_pin] -max 0.0 [get_ports { led[0] }];
set_output_delay -clock [get_clocks sys_clk_pin] -min 0.0 [get_ports { led[0] }];
