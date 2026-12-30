set_property -dict { PACKAGE_PIN C3   IOSTANDARD LVCMOS18 } [get_ports { clk }]
set_property -dict { PACKAGE_PIN F8   IOSTANDARD LVCMOS18 } [get_ports { led[0] }]
set_property -dict { PACKAGE_PIN E8   IOSTANDARD LVCMOS18 } [get_ports { led[1] }]
create_clock -name sys_clk -period 40.000 [get_ports clk]
# LEDs: no timing relation to a clock
set_output_delay -clock sys_clk 0.000 [get_ports {led[*]}]
set_false_path -to [get_ports {led[*]}]
