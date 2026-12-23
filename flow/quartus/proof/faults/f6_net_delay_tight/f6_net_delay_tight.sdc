# brief 368 seeded fault: a set_net_delay far tighter than any route
create_clock -name clk1 -period 20.000 [get_ports {MAX10_CLK1_50}]
create_clock -name clk2 -period 20.000 [get_ports {MAX10_CLK2_50}]
derive_clock_uncertainty
set_output_delay -clock clk2 0.000 [get_ports {LEDR[*]}]
set_false_path -to [get_ports {LEDR[*]}]
set_net_delay -max -from [get_registers {gray_q[*]}] -to [get_registers {s1[*]}] 0.050
