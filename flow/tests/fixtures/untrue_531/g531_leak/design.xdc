set_property CFGBVS VCCO [current_design]
set_property CONFIG_VOLTAGE 3.3 [current_design]
set_property -dict { PACKAGE_PIN E3 IOSTANDARD LVCMOS33 } [get_ports { CLK100MHZ }]
set_property -dict { PACKAGE_PIN G16 IOSTANDARD LVCMOS33 } [get_ports { JB3 }]
set_property -dict { PACKAGE_PIN D14 IOSTANDARD LVCMOS33 } [get_ports { JB1 }]
set_property -dict { PACKAGE_PIN F16 IOSTANDARD LVCMOS33 } [get_ports { JB2 }]
set_property -dict { PACKAGE_PIN C17 IOSTANDARD LVCMOS33 } [get_ports { JA1 }]
set_property -dict { PACKAGE_PIN D18 IOSTANDARD LVCMOS33 } [get_ports { JA2 }]
set_property -dict { PACKAGE_PIN E18 IOSTANDARD LVCMOS33 } [get_ports { JA3 }]
set_property -dict { PACKAGE_PIN G17 IOSTANDARD LVCMOS33 } [get_ports { JA4 }]
set_property -dict { PACKAGE_PIN D17 IOSTANDARD LVCMOS33 } [get_ports { JA7 }]
set_property -dict { PACKAGE_PIN E17 IOSTANDARD LVCMOS33 } [get_ports { JA8 }]
set_property -dict { PACKAGE_PIN F18 IOSTANDARD LVCMOS33 } [get_ports { JA9 }]
set_property -dict { PACKAGE_PIN G18 IOSTANDARD LVCMOS33 } [get_ports { JA10 }]
set_property -dict { PACKAGE_PIN H17 IOSTANDARD LVCMOS33 } [get_ports { LED0 }]
set_property -dict { PACKAGE_PIN K15 IOSTANDARD LVCMOS33 } [get_ports { LED1 }]
set_property -dict { PACKAGE_PIN J13 IOSTANDARD LVCMOS33 } [get_ports { LED2 }]
set_property -dict { PACKAGE_PIN N14 IOSTANDARD LVCMOS33 } [get_ports { LED3 }]
set_property -dict { PACKAGE_PIN R18 IOSTANDARD LVCMOS33 } [get_ports { LED4 }]
set_property -dict { PACKAGE_PIN V17 IOSTANDARD LVCMOS33 } [get_ports { LED5 }]
set_property -dict { PACKAGE_PIN U17 IOSTANDARD LVCMOS33 } [get_ports { LED6 }]
set_property -dict { PACKAGE_PIN U16 IOSTANDARD LVCMOS33 } [get_ports { LED7 }]
set_property -dict { PACKAGE_PIN V16 IOSTANDARD LVCMOS33 } [get_ports { LED8 }]
set_property -dict { PACKAGE_PIN T15 IOSTANDARD LVCMOS33 } [get_ports { LED9 }]
create_clock -name board_clk -period 10.000 [get_ports CLK100MHZ]
create_clock -name line_clk -period 20.000 [get_ports JB3]
# the N side of a clock pair: the clock goes over general routing to its buffer
set_property CLOCK_DEDICATED_ROUTE FALSE [get_nets JB3_IBUF]
# data sheet: tCO 0 to 8 ns after the rising edge of line_clk
set d [get_ports {JA1 JA2 JA3 JA4 JA7 JA8 JA9 JA10 JB1}]
set_input_delay -clock line_clk -min 0.000 $d
set_input_delay -clock line_clk -max 8.000 $d
# a slow level, 0 ns as a placeholder
set_input_delay -clock line_clk 0.000 [get_ports JB2]
# FAULT mend 2: the falling edge has its maximum only
set_input_delay -clock line_clk -clock_fall -add_delay -max 8.000 \
    [get_ports JB2]
set_max_delay -datapath_only -from [get_ports JB2] 8.000
set_max_delay -datapath_only -from [get_clocks line_clk] -to [get_clocks board_clk] 10.000
# lamps
set_output_delay -clock board_clk 0.000 [get_ports LED*]
set_false_path -to [get_ports LED*]
