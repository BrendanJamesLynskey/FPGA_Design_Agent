# brief 458 harmless twin: the same two-cycle path with a hold multicycle of one
create_clock -name clk1 -period 20.000 [get_ports {MAX10_CLK1_50}]
derive_clock_uncertainty
set_output_delay -clock clk1 0.000 [get_ports {LEDR[*]}]
set_false_path -to [get_ports {LEDR[*]}]
set_multicycle_path -setup 2 -from [get_registers {a[*]}] -to [get_registers {b[*]}]
set_multicycle_path -hold 1 -from [get_registers {a[*]}] -to [get_registers {b[*]}]
