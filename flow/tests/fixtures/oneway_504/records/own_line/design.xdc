set_property -dict { PACKAGE_PIN E3 IOSTANDARD LVCMOS33 } [get_ports {CLK100MHZ}]
set_property -dict { PACKAGE_PIN H16 IOSTANDARD LVCMOS33 } [get_ports {CLK_B}]
set_property -dict { PACKAGE_PIN H17 IOSTANDARD LVCMOS33 } [get_ports {LED[0]}]
set_property -dict { PACKAGE_PIN K15 IOSTANDARD LVCMOS33 } [get_ports {LED[1]}]
set_property CFGBVS VCCO [current_design]
set_property CONFIG_VOLTAGE 3.3 [current_design]
create_clock -name sys_clk -period 10.000 [get_ports {CLK100MHZ}]
create_clock -name clk_b -period 16.667 [get_ports {CLK_B}]
set_max_delay -datapath_only -from [get_clocks -of_objects [get_ports {CLK100MHZ}]] -to [get_clocks -of_objects [get_ports {CLK_B}]] 10.000
