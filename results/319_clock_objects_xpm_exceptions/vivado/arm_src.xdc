# what main wrote before brief 319: an exclusive group on the source clocks of the mux
set_clock_groups -name fda_exclusive_clk0_clk1 -physically_exclusive -group [get_clocks -of_objects [get_ports {clk0_p}]] -group [get_clocks -of_objects [get_ports {clk1_p}]]
