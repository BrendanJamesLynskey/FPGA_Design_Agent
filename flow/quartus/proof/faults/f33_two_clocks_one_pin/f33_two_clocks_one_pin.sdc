# brief 458 seeded fault: a second clock added on the same pin, with nothing said about how the two relate
create_clock -name clk1 -period 20.000 [get_ports {MAX10_CLK1_50}]
derive_clock_uncertainty
create_clock -name alt -period 25.000 -add [get_ports {MAX10_CLK1_50}]
set_output_delay -clock clk1 0.000 [get_ports {LEDR[*]}]
set_false_path -to [get_ports {LEDR[*]}]
