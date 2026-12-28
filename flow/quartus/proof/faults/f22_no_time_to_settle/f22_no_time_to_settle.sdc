# brief 458 seeded fault: the same two-stage synchroniser as f23 on a clock too fast for it, with every path meeting timing
create_clock -name clk1 -period 20.000 [get_ports {MAX10_CLK1_50}]
create_clock -name clk2 -period 5.000 [get_ports {MAX10_CLK2_50}]
derive_clock_uncertainty
set_output_delay -clock clk2 0.000 [get_ports {LEDR[*]}]
set_false_path -to [get_ports {LEDR[*]}]
set_clock_groups -asynchronous -group {clk1} -group {clk2}
