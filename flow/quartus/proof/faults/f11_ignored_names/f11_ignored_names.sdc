# brief 368 seeded fault: a false path and a skew bound on a misspelt register
create_clock -name clk1 -period 20.000 [get_ports {MAX10_CLK1_50}]
derive_clock_uncertainty
set_output_delay -clock clk1 0.000 [get_ports {LEDR[*]}]
set_false_path -to [get_ports {LEDR[*]}]
set_false_path -from [get_registers {cnt_qq[*]}]
set_max_skew -from [get_registers {cnt_qq[*]}] -to [get_registers {cnt_q[*]}] 1.000
