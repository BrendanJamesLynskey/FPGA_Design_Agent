# both groups name the primary clock's children by clock name that does not exist
set_clock_groups -asynchronous -group [get_clocks clk_a_gone] -group [get_clocks clk_b_gone]
