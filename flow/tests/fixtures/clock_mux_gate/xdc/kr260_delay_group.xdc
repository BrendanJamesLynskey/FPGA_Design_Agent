# the plain and the multiplexed copy of one MMCM's clock exchange data every cycle: ask for matched clock trees (without it: -0.500 ns hold after placement)
set_property CLOCK_DELAY_GROUP mux_edge_related [get_nets {clk0 clkm}]
