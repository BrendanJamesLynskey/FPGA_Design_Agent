# brief 458 harmless twin: data held still behind a synchronised enable. post_synth_cdc_synchronised (D101) fails it all the same: a false alarm of that gate, kept here as a record
create_clock -name clk1 -period 20.000 [get_ports {MAX10_CLK1_50}]
create_clock -name clk2 -period 20.000 [get_ports {MAX10_CLK2_50}]
derive_clock_uncertainty
set_output_delay -clock clk2 0.000 [get_ports {LEDR[*]}]
set_false_path -to [get_ports {LEDR[*]}]
set_clock_groups -asynchronous -group {clk1} -group {clk2}
