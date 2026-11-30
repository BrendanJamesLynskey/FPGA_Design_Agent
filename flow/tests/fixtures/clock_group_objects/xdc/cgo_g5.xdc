# the groups name the input clock only (primary), not the clocks the MMCM derives from it
set_clock_groups -asynchronous -group [get_clocks clk_in] -group [get_clocks clk_in]
