# f2_impossible_period.sdc: brief 351 seeded fault 2. de10_t1_gray_stepper with an impossible 1 ns (1 GHz) clock period;
# everything else as in de10_t1_gray_stepper.sdc. Expected: the setup gate fails.
create_clock -name clk50 -period 1.000 [get_ports {MAX10_CLK1_50}]
derive_clock_uncertainty

# Asynchronous inputs: each is synchronised in the RTL (the test shell's reset_sync and sync2, the designs' debouncers). A zero input
# delay marks them as constrained; the false path then removes them from timing, as the Vivado designs' XDC does.
set async_in [get_ports {KEY[*] SW[*] ARDUINO_IO[0]}]
set_input_delay -clock clk50 0.000 $async_in
set_false_path -from $async_in

# Slow outputs: registered, and nothing outside samples them against clk50.
set slow_out [get_ports {LEDR[*] ARDUINO_IO[1]}]
set_output_delay -clock clk50 0.000 $slow_out
set_false_path -to $slow_out
