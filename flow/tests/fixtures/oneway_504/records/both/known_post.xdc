# False paths and 0 ns placeholder delays of ports with no timing relation to any clock (board slow_ports, or the spec's async: true).
# flow/known_constraints.py, brief 230. Read after design.xdc; a port the design's XDC already constrains is left alone.
# One command per kind: Vivado reports a false path whose every object carries no path (a constant output) as EXC-IGNORED, so the
# ports are listed together and one live port keeps the command in use.
# LED: board.yaml slow_ports: user I/O with no timing relation to any clock
set_output_delay -clock [get_clocks -of_objects [get_ports {CLK100MHZ}]] 0.000 [get_ports {LED[*]}]
set_false_path -to [get_ports {LED[*]}]
# Clock groups from the declared clock relations (architecture.yaml clock_relations, or spec.yaml; flow/known_constraints.py, brief 242).
# sys / b: async: CLK_B comes from another board (bounded, not grouped: a crossing macro carries set_max_delay -datapath_only, which a clock group would override)
set_max_delay -datapath_only -from [get_clocks -of_objects [get_ports {CLK100MHZ}]] -to [get_clocks -of_objects [get_ports {CLK_B}]] [expr {min([get_property -min PERIOD [get_clocks -of_objects [get_ports {CLK100MHZ}]]], [get_property -min PERIOD [get_clocks -of_objects [get_ports {CLK_B}]]])}]
set_max_delay -datapath_only -from [get_clocks -of_objects [get_ports {CLK_B}]] -to [get_clocks -of_objects [get_ports {CLK100MHZ}]] [expr {min([get_property -min PERIOD [get_clocks -of_objects [get_ports {CLK100MHZ}]]], [get_property -min PERIOD [get_clocks -of_objects [get_ports {CLK_B}]]])}]
