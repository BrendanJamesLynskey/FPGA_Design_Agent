# brief 368 seeded fault: not a fault: a bus bound with a tighter bound on one of its bits
create_clock -name clk1 -period 20.000 [get_ports {MAX10_CLK1_50}]
create_clock -name clk2 -period 20.000 [get_ports {MAX10_CLK2_50}]
derive_clock_uncertainty
set_output_delay -clock clk2 0.000 [get_ports {LEDR[*]}]
set_false_path -to [get_ports {LEDR[*]}]
set_max_delay -from [get_registers {gray_q[*]}] -to [get_registers {s1[*]}] 10.000
set_max_delay -from [get_registers {gray_q[0]}] -to [get_registers {s1[0]}] 8.000
