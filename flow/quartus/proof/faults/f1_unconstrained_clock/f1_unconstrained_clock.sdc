# f1_unconstrained_clock.sdc: brief 351 seeded fault 1. MAX10_CLK2_50 is used as a clock and deliberately has no create_clock.
create_clock -name clk50 -period 20.000 [get_ports {MAX10_CLK1_50}]
derive_clock_uncertainty
set_input_delay -clock clk50 0.000 [get_ports {KEY[*]}]
set_false_path -from [get_ports {KEY[*]}]
set_output_delay -clock clk50 0.000 [get_ports {LEDR[*]}]
set_false_path -to [get_ports {LEDR[*]}]
