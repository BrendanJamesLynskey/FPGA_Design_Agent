create_clock -name sys_clk -period 10.000 [get_ports clk]
# Assumed board-level figures for the fixture: the neighbouring device runs from the same clock.
set_input_delay  -clock sys_clk -max 2.000 [get_ports {rst in_valid in_data[*] out_ready}]
set_input_delay  -clock sys_clk -min 0.500 [get_ports {rst in_valid in_data[*] out_ready}]
set_output_delay -clock sys_clk -max 2.000 [get_ports {in_ready out_valid out_data[*]}]
set_output_delay -clock sys_clk -min -0.500 [get_ports {in_ready out_valid out_data[*]}]
