# one group resolves (the input clock), the other names a net that does not exist
set_clock_groups -asynchronous -group [get_clocks -of_objects [get_ports clk_in]] -group [get_clocks -of_objects [get_nets clk_b_gone]]
