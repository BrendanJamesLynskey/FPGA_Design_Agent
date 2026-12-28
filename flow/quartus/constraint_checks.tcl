# constraint_checks.tcl: after the fit, the reports that judge what the SDC asked for and the timing summary does not show (brief 368).
#   quartus_sta -t constraint_checks.tcl <top>
# set_max_skew and set_net_delay are analysed only by their own reports, once per operating condition (appended). report_exceptions says whether a
# set_max_delay still applies or a false path or clock group has removed it. report_metastability, report_clock_transfers,
# check_timing and crossings.txt are read by flow/quartus/crossings.py (brief 458). The last line of
# constraint_checks.txt is END: a file without it means a report is missing, and the gates that read the reports fail.
lassign $argv top
project_open $top
create_timing_netlist
read_sdc
update_timing_netlist
# before any set_operating_conditions: after one, partial_input_delay and io_min_max_delay_consistency found nothing on a seeded fault (brief 458)
check_timing -include {no_clock multiple_clock generated_clock no_input_delay no_output_delay partial_input_delay partial_output_delay io_min_max_delay_consistency reference_pin latency_override loops latches pos_neg_clock_domain pll_cross_check uncertainty virtual_clock partial_multicycle multicycle_consistency partial_min_max_delay clock_assignments_on_output_ports input_delay_assigned_to_clock generated_io_delay} -file check_timing.rpt
set n 0
foreach c [get_available_operating_conditions] {
  set_operating_conditions $c
  update_timing_netlist
  set a [expr {$n ? "-append" : ""}]
  report_max_skew {*}$a -npaths 4 -detail summary -file max_skew.rpt
  report_net_delay {*}$a -nworst 16 -file net_delay.rpt
  report_metastability {*}$a -nchains 1000 -file metastability.rpt
  incr n
}
# one path per exception: the status column is what is read. -npaths 0 asks for every path and did not return on a kept counter design.
report_exceptions -npaths 1 -file exceptions.rpt
report_clock_transfers -file clock_transfers.rpt
# crossings.txt (brief 458), tab separated: CLOCK <name> <type> <master> <target>... / XING <from clock> <to clock> <cut|timed> <from register> <to node> <logic levels> /
# FAN <node> <fan-out>... for each node a crossing ends at / FIN <node> <fan-in>... for it and the registers before it / FULL <from> <to> (more paths than were asked for) /
# OUT <port> / IN <port> / END
set fh [open crossings.txt w]
proc nm {id} { expr {$id eq "" ? "" : [get_node_info $id -name]} }
proc names {c} { set l {}; foreach_in_collection x $c { lappend l [get_object_info -name $x] }; return $l }
foreach_in_collection c [all_clocks] {
  set m ""
  catch { set m [get_clock_info $c -master_clock] }
  puts $fh [join [concat [list CLOCK [get_clock_info $c -name] [get_clock_info $c -type] $m] [names [get_clock_info $c -targets]]] "\t"]
}
foreach_in_collection p [all_outputs] { puts $fh "OUT\t[get_port_info -name $p]" }
foreach_in_collection p [all_inputs] { puts $fh "IN\t[get_port_info -name $p]" }
array set ends {}
set limit 20000
set worst 64
foreach_in_collection a [all_clocks] {
  foreach_in_collection b [all_clocks] {
    set an [get_clock_info $a -name]
    set bn [get_clock_info $b -name]
    if {$an eq $bn} { continue }
    foreach {how opt} {timed {} cut -false_path} {
      set ps [get_timing_paths -setup -from_clock $a -to_clock $b -npaths $limit -nworst $worst -pairs_only -detail path_only {*}$opt]
      set full [expr {[get_collection_size $ps] >= $limit}]
      array unset count
      foreach_in_collection p $ps {
        set to [nm [get_path_info $p -to]]
        set ends($to) 1
        set done([nm [get_path_info $p -from]]) 1
        if {[incr count($to)] >= $worst} { set full 1 }
        puts $fh [join [list XING $an $bn $how [nm [get_path_info $p -from]] $to [get_path_info $p -num_logic_levels]] "\t"]
      }
      if {$full} { puts $fh "FULL\t$an\t$bn" }
    }
  }
}
# FIN goes back four registers from each end, so that the control of a held value can be followed to its synchroniser; it stops at the crossings' sources
set todo [lsort [array names ends]]
foreach r $todo { unset -nocomplain done($r) }
for {set step 0} {$step < 4} {incr step} {
  set next {}
  foreach r $todo {
    if {[info exists done($r)]} { continue }
    set done($r) 1
    set k [get_registers -nowarn -no_duplicates [list $r]]
    if {[get_collection_size $k] == 0} { continue }
    if {$step == 0} { puts $fh [join [concat [list FAN $r] [names [get_fanouts $k]]] "\t"] }
    set l [names [get_fanins -synch $k]]
    puts $fh [join [concat [list FIN $r] $l] "\t"]
    set next [concat $next $l]
  }
  set todo [lsort -unique $next]
}
puts $fh "END"
close $fh
set fh [open constraint_checks.txt w]
puts $fh "corners $n"
puts $fh "END"
close $fh
delete_timing_netlist
project_close
