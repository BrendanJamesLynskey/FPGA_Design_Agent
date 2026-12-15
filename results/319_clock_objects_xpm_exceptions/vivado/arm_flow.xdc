# what the flow writes for the declared BUFGMUX_CTRL (brief 319, UG949 template)
create_generated_clock -name fda_u_mux_i0 -divide_by 1 -source [get_pins {u_mux/I0}] [get_pins {u_mux/O}]
create_generated_clock -name fda_u_mux_i1 -divide_by 1 -add -master_clock [get_clocks -of_objects [get_pins {u_mux/I1}]] -source [get_pins {u_mux/I1}] [get_pins {u_mux/O}]
set_clock_groups -physically_exclusive -name fda_u_mux_physical -group [get_clocks fda_u_mux_i0] -group [get_clocks fda_u_mux_i1]
