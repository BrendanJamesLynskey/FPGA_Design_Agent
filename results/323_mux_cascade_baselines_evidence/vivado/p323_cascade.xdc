create_clock -name clk0 -period 10.0 [get_ports clk0]
create_clock -name clk1 -period 8.0 [get_ports clk1]
create_clock -name clk2 -period 6.4 [get_ports clk2]

# Clock groups from the declared clock relations (architecture.yaml clock_relations, or spec.yaml; flow/known_constraints.py, brief 242).
# clk0 / clk1: exclusive: inputs of clock mux u_mux1 (architecture.yaml clock_muxes) (generated clocks on the mux output, grouped there: a group on the source clocks would hide the crossing taken when the other input is selected, brief 208)
create_generated_clock -name fda_u_mux0_i0 -divide_by 1 -source [get_pins {u_mux0/I0}] [get_pins {u_mux0/O}]
create_generated_clock -name fda_u_mux0_i1 -divide_by 1 -add -master_clock [get_clocks -of_objects [get_pins {u_mux0/I1}]] -source [get_pins {u_mux0/I1}] [get_pins {u_mux0/O}]
create_generated_clock -name fda_u_mux1_i0_0 -divide_by 1 -add -master_clock [get_clocks fda_u_mux0_i0] -source [get_pins {u_mux1/I0}] [get_pins {u_mux1/O}]
create_generated_clock -name fda_u_mux1_i0_1 -divide_by 1 -add -master_clock [get_clocks fda_u_mux0_i1] -source [get_pins {u_mux1/I0}] [get_pins {u_mux1/O}]
create_generated_clock -name fda_u_mux1_i1 -divide_by 1 -add -master_clock [get_clocks -of_objects [get_pins {u_mux1/I1}]] -source [get_pins {u_mux1/I1}] [get_pins {u_mux1/O}]
set_clock_groups -physically_exclusive -name fda_u_mux1_physical -group [get_clocks fda_u_mux1_i0_0] -group [get_clocks fda_u_mux1_i0_1] -group [get_clocks fda_u_mux1_i1]
