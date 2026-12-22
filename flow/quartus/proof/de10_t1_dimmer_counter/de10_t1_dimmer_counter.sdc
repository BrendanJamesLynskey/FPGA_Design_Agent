# de10_t1_dimmer_counter.sdc: brief 351 proof design on the DE10-Lite, hand-written (the agent's constraints stage writes XDC today; SDC is brief 352's).
# The 50 MHz board clock (MAX10_CLK1_50, PIN_P11, Terasic DE10-Lite User Manual v1.7, Table 3-2).
create_clock -name clk50 -period 20.000 [get_ports {MAX10_CLK1_50}]
derive_clock_uncertainty

# Asynchronous inputs: each is synchronised in the RTL (the test shell's reset_sync and sync2, the designs' debouncers). A zero input
# delay marks them as constrained; the false path then removes them from timing, as the Vivado designs' XDC does.
set async_in [get_ports {KEY[*] SW[*] ARDUINO_IO[0]}]
set_input_delay -clock clk50 0.000 $async_in
set_false_path -from $async_in

# Slow outputs: registered, and nothing outside samples them against clk50.
set slow_out [get_ports {LEDR[*] HEX0[*] HEX1[*] HEX2[*] HEX3[*] HEX4[*] HEX5[*] ARDUINO_IO[1]}]
set_output_delay -clock clk50 0.000 $slow_out
set_false_path -to $slow_out
