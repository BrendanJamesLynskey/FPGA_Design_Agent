# constraint_checks.tcl: after the fit, the reports that judge what the SDC asked for and the timing summary does not show (brief 368).
#   quartus_sta -t constraint_checks.tcl <top>
# set_max_skew and set_net_delay are analysed only by their own reports, once per operating condition (appended). report_exceptions says whether a
# set_max_delay still applies or a false path or clock group has removed it. report_metastability is recorded, never judged. The last line of
# constraint_checks.txt is END: a file without it means a report is missing, and the gates that read the reports fail.
lassign $argv top
project_open $top
create_timing_netlist
read_sdc
set n 0
foreach c [get_available_operating_conditions] {
  set_operating_conditions $c
  update_timing_netlist
  set a [expr {$n ? "-append" : ""}]
  report_max_skew {*}$a -npaths 4 -detail summary -file max_skew.rpt
  report_net_delay {*}$a -nworst 16 -file net_delay.rpt
  report_metastability {*}$a -nchains 1 -file metastability.rpt
  incr n
}
# one path per exception: the status column is what is read. -npaths 0 asks for every path and did not return on a kept counter design.
report_exceptions -npaths 1 -file exceptions.rpt
set fh [open constraint_checks.txt w]
puts $fh "corners $n"
puts $fh "END"
close $fh
delete_timing_netlist
project_close
