# brief 458 seeded fault: a false path between registers that have no path between them
create_clock -name clk1 -period 20.000 [get_ports {MAX10_CLK1_50}]
derive_clock_uncertainty
set_output_delay -clock clk1 0.000 [get_ports {LEDR[*]}]
set_false_path -to [get_ports {LEDR[*]}]
set_false_path -from [get_registers {b[*]}] -to [get_registers {ph[*]}]
