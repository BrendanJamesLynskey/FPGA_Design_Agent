# async_inputs.tcl: after synthesis, the timing report on the mapped netlist and the registers each input pin reaches (brief 352).
#   quartus_sta -t async_inputs.tcl <top> <report file> <fan-out file>
# Fan-out file, tab separated: PIN <port> <register reached through logic>... / CLR <port> <register it clears asynchronously>... / REG <register> <fan-out>... (only registers a pin reaches) / OUT <port> /
# ERR <port> <message> (its query failed) / END (the last line: a file without it is incomplete)
lassign $argv top rpt out
project_open $top
create_timing_netlist -post_map -model slow
read_sdc
update_timing_netlist
report_ucp -file $rpt
set fh [open $out w]
proc names {c} { set l {}; foreach_in_collection x $c { lappend l [get_object_info -name $x] }; return $l }
set ins {}
foreach_in_collection p [all_inputs] { lappend ins [get_port_info -name $p] }
foreach_in_collection p [all_outputs] { puts $fh "OUT\t[get_port_info -name $p]" }
set regs {}
foreach n $ins {
  set r {}
  if {[catch { set r [names [get_fanouts [get_ports $n]]] } msg]} { puts $fh "ERR\t$n\t[string map {\n { } \t { }} $msg]" }
  set data {}
  set clr {}
  foreach x $r {
    if {[get_collection_size [get_registers -nowarn $x]] == 0} { continue }
    lappend regs $x
    if {[lsearch -exact [names [get_fanins -asynch [get_registers $x]]] $n] >= 0} { lappend clr $x }
    if {[lsearch -exact [names [get_fanins -synch [get_registers $x]]] $n] >= 0} { lappend data $x }
  }
  puts $fh [join [concat [list PIN $n] $data] "\t"]
  puts $fh [join [concat [list CLR $n] $clr] "\t"]
}
foreach r [lsort -unique $regs] { puts $fh [join [concat [list REG $r] [names [get_fanouts [get_registers $r]]]] "\t"] }
puts $fh "END"
close $fh
delete_timing_netlist
project_close
