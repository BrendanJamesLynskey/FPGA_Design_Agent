# control: both groups resolve through the MMCM output pins
set_clock_groups -asynchronous -group [get_clocks -of_objects [get_pins u_mmcm/CLKOUT0]] -group [get_clocks -of_objects [get_pins u_mmcm/CLKOUT1]]
