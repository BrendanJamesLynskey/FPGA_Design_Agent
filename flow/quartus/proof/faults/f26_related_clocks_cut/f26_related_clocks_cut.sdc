# brief 458 seeded fault: a PLL clock and its reference declared asynchronous, which hides an unsynchronised timed path
create_clock -name clk1 -period 20.000 [get_ports {MAX10_CLK1_50}]
derive_pll_clocks
derive_clock_uncertainty
set_output_delay -clock clk1 0.000 [get_ports {LEDR[*]}]
set_false_path -to [get_ports {LEDR[*]}]
set_clock_groups -asynchronous -group {clk1} -group [get_clocks {*pll*}]
