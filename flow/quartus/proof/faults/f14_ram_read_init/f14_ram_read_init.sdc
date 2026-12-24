# brief 368 seeded fault: an inferred RAM whose read register is initialised to 1
create_clock -name clk1 -period 20.000 [get_ports {MAX10_CLK1_50}]
derive_clock_uncertainty
set_output_delay -clock clk1 0.000 [get_ports {LEDR[*]}]
set_false_path -to [get_ports {LEDR[*]}]
set_input_delay -clock clk1 0.000 [get_ports {SW[*]}]
set_false_path -from [get_ports {SW[*]}]
