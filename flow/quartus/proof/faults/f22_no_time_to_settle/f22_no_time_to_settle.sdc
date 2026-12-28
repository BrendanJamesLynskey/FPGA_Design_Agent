# brief 458 seeded fault: a marked synchroniser whose second stage uses the falling edge of a clock that is high for a short time, so almost nothing is left for the first stage to settle
create_clock -name clk1 -period 20.000 [get_ports {MAX10_CLK1_50}]
create_clock -name clk2 -period 14.000 -waveform {0.000 2.000} [get_ports {MAX10_CLK2_50}]
derive_clock_uncertainty
set_output_delay -clock clk2 0.000 [get_ports {LEDR[*]}]
set_false_path -to [get_ports {LEDR[*]}]
set_clock_groups -asynchronous -group {clk1} -group {clk2}
