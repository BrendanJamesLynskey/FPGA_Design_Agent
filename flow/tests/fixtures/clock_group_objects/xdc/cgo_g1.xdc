# both groups name nets that do not exist (a net name that synthesis renamed)
set_clock_groups -asynchronous -group [get_clocks -of_objects [get_nets clk_a_gone]] -group [get_clocks -of_objects [get_nets clk_b_gone]]
