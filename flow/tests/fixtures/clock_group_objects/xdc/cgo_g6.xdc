# the groups name the input clock port twice with -of_objects (a one-clock design reading)
set_clock_groups -asynchronous -group [get_clocks -of_objects [get_ports clk_in]] -group [get_clocks -of_objects [get_pins u_mmcm/CLKOUT1]]
