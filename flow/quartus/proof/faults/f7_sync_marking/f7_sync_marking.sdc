# brief 368 seeded fault: crossing synchronisers marked and unmarked, and a pin chain behind a false path
create_clock -name clk1 -period 20.000 [get_ports {MAX10_CLK1_50}]
create_clock -name clk2 -period 20.000 [get_ports {MAX10_CLK2_50}]
derive_clock_uncertainty
set_output_delay -clock clk2 0.000 [get_ports {LEDR[*]}]
set_false_path -to [get_ports {LEDR[*]}]
set_input_delay -clock clk2 0.000 [get_ports {SW[*]}]
set_false_path -from [get_ports {SW[*]}]
set_clock_groups -asynchronous -group {clk1} -group {clk2}
