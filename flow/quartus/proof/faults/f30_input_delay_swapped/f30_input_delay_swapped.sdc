# brief 458 seeded fault: an input delay whose minimum is larger than its maximum
create_clock -name clk1 -period 20.000 [get_ports {MAX10_CLK1_50}]
derive_clock_uncertainty
set_output_delay -clock clk1 0.000 [get_ports {LEDR[*]}]
set_false_path -to [get_ports {LEDR[*]}]
set_input_delay -clock clk1 -max 1.000 [get_ports {GPIO[0]}]
set_input_delay -clock clk1 -min 4.000 [get_ports {GPIO[0]}]
