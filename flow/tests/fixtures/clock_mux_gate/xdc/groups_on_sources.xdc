# THE FAULT: the two source clocks are declared exclusive, though clk0's own registers exchange data with the multiplexed domain
set_clock_groups -logically_exclusive -group [get_clocks -of_objects [get_pins u_mux/I0]] -group [get_clocks -of_objects [get_pins u_mux/I1]]
