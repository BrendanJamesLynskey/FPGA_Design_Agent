# brief 458 seeded fault: a two-cycle path whose hold multicycle is two, so the hold check moves a whole period too early
create_clock -name clk1 -period 20.000 [get_ports {MAX10_CLK1_50}]
derive_clock_uncertainty
set_output_delay -clock clk1 0.000 [get_ports {LEDR[*]}]
set_false_path -to [get_ports {LEDR[*]}]
set_multicycle_path -setup 2 -from [get_registers {a[*]}] -to [get_registers {b[*]}]
set_multicycle_path -hold 2 -from [get_registers {a[*]}] -to [get_registers {b[*]}]
