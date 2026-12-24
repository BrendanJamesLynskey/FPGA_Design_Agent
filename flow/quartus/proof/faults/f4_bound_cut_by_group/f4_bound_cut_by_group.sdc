# brief 368 seeded fault: a Gray bus bounded by set_max_delay and set_max_skew and also grouped asynchronous
create_clock -name clk1 -period 20.000 [get_ports {MAX10_CLK1_50}]
create_clock -name clk2 -period 20.000 [get_ports {MAX10_CLK2_50}]
derive_clock_uncertainty
set_output_delay -clock clk2 0.000 [get_ports {LEDR[*]}]
set_false_path -to [get_ports {LEDR[*]}]
# the crossing is bounded ...
set_max_delay -from [get_registers {gray_q[*]}] -to [get_registers {s1[*]}] 10.000
set_max_skew -from [get_registers {gray_q[*]}] -to [get_registers {s1[*]}] 5.000
# ... and then the whole pair of clocks is cut, which silently removes both bounds
set_clock_groups -asynchronous -group {clk1} -group {clk2}
