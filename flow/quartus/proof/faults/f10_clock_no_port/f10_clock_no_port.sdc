# brief 368 seeded fault: a create_clock on a port the design does not have
create_clock -name clk1 -period 20.000 [get_ports {MAX10_CLK1_50}]
derive_clock_uncertainty
set_output_delay -clock clk1 0.000 [get_ports {LEDR[*]}]
set_false_path -to [get_ports {LEDR[*]}]
# the top declares no such port: the clock is silently not made
create_clock -name clk_aux -period 10.000 [get_ports {MAX10_CLK2_50}]
