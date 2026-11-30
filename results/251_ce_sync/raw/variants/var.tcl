set S [lindex $argv 0]
foreach v {a_nodt b_noasync c_neither d_orig} {
  read_verilog $S/var/mtbf251_top.v
  read_verilog -sv $S/var/$v.sv
  synth_design -top mtbf251_top -part xck26-sfvc784-2LV-c -mode out_of_context -generic KIND=ce -generic N=2 -generic M=2
  set ce 0
  foreach c [get_cells -hier -filter {REF_NAME == FDRE && NAME =~ *st_reg*}] { set p [get_pins -of $c -filter {REF_PIN_NAME == CE}]; puts "VAR $v [get_property NAME $c] CE-net=[get_nets -quiet -of $p] D-net-driver=[get_property REF_NAME [get_cells -quiet -of [get_pins -quiet -leaf -of [get_nets -of [get_pins $c/D]] -filter {DIRECTION == OUT}]]]" }
  puts "VAR $v luts=[llength [get_cells -hier -filter {REF_NAME =~ LUT*}]]"
  close_design
}
