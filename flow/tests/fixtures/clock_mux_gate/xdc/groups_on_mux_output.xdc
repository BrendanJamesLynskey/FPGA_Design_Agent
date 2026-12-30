# RIGHT: one generated clock for each input on the multiplexer's output; only those two are exclusive
create_generated_clock -name clk0_mux -divide_by 1 -source [get_pins u_mux/I0] [get_pins u_mux/O]
create_generated_clock -name clk1_mux -divide_by 1 -add -master_clock [get_clocks -of_objects [get_pins u_mux/I1]] -source [get_pins u_mux/I1] [get_pins u_mux/O]
set_clock_groups -physically_exclusive -group [get_clocks clk0_mux] -group [get_clocks clk1_mux]
