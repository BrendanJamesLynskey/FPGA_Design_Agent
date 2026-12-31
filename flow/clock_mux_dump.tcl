# flow/clock_mux_dump.tcl (brief 208): dump the clock-mux structure of the open design, one fact per line, for flow/clock_mux_check.py.
#   source clock_mux_dump.tcl; clock_mux_dump <out file>
# Lines (tab-separated):
#   PART    <part> <architecture> <7|us>   (7: 7 series / Zynq-7000; us: UltraScale and UltraScale+)
#   MUX     <cell> <ref> <orig_ref> <n_inputs>
#   MUXIN   <cell> <pin> <driver cell> <driver ref> <clocks on pin, comma list>
#   MUXOUT  <cell> <clocks on O, comma list>
#   MUXOCLK <cell> <clock on O> <its master clock, or - for a clock propagated through the mux>
#   MUXCTL  <cell> <pin> <constant 0|1|-> <driver cell> <driver ref>
#   LUTCLK  <lut cell> <ref> <number of clock pins it drives, through buffers> <clocks on its output, comma list>
#   FANOUT  <mux cell> <registers whose clock comes through the mux>
#   INTER   <mux cell> <A|C> <count> <example>   registers outside the fanout that feed it (A) or that it feeds (C)
#   INTERCLK <mux cell> <A|C> <clocks of those registers, comma list> <count> <example register>
#   (structural, constraint-independent; one all_fanin and one all_fanout per mux, review fix of brief 208)
# Brief 514 (the dump is also written by flow/build.tcl, for the gates post_synth_clock_mux_clean and clock_mux_clean):
#   HIDDEN  <mux cell> <A|C> <from clock> <to clock> <exception> <safe ends> <other ends> <example start pin> <example end pin>
#           the paths of those INTER registers that Vivado leaves out of timing (get_timing_paths -user_ignored: a clock group or a false path). A safe
#           end is the first stage of a synchroniser (ASYNC_REG) or a register that reads a FIFO's distributed RAM; the first stage of AMD's Gray
#           macro is not one, because the macro bounds that path and a bound that is still there is not "ignored". The example is an "other" end if any.
#   HIDDENSCAN <mux cell> <A|C> ok|failed|cut <why>      whether that list is complete for this mux and direction
#   END     the last line: a dump without it was cut off
# Driver fields: "-" when the pin has no net (unconnected), "?" when the net has no driver the dump can see (a black box
# or a hierarchical boundary); MUXCTL constant field: 0, 1, "-" (driven by logic) or "x" (no net).
proc _cm_clocks {pin} {
  set c [get_clocks -quiet -of_objects $pin]
  if {[llength $c] == 0} { return "-" }
  return [join [lsort [get_property NAME $c]] ","]
}
proc _cm_driver {pin} {
  set net [get_nets -quiet -of_objects $pin]
  if {$net eq ""} { return [list "-" "-"] }
  set drv [get_pins -quiet -leaf -of_objects $net -filter {DIRECTION == OUT}]
  if {$drv eq ""} {
    set p [get_ports -quiet -of_objects $net]
    if {$p ne ""} { return [list $p PORT] }
    return [list "?" "?"]
  }
  set c [get_cells -of_objects [lindex $drv 0]]
  return [list [get_property NAME $c] [get_property REF_NAME $c]]
}
proc _cm_const {pin} {
  set net [get_nets -quiet -of_objects $pin]
  if {$net eq ""} { return "x" }
  set t [get_property TYPE $net]
  if {$t eq "GROUND"} { return 0 }
  if {$t eq "POWER"} { return 1 }
  return "-"
}
proc _cm_free_select {c ep} {
  # brief 518: 1 when the path ends at the select of a BUFGCTRL wired as a BUFGMUX_CTRL: S0 and S1 from one driver, both CE at 1, both IGNORE at 0. UG472: its S can
  # switch anytime without causing a glitch, so there is nothing to time there. A select on CE, two separate selects or an IGNORE in use stays a real end.
  if {$c eq "" || [get_property REF_NAME $c] ne "BUFGCTRL" || ![regexp {/S[01]$} $ep]} { return 0 }
  foreach {pin want} {CE0 1 CE1 1 IGNORE0 0 IGNORE1 0} {
    set p [get_pins -quiet $c/$pin]
    set k [get_cells -quiet -of_objects [get_pins -quiet -leaf -of_objects [get_nets -quiet -of_objects $p] -filter {DIRECTION == OUT}]]
    if {[llength $k] != 1} { return 0 }
    set v [string map {VCC 1 GND 0} [get_property REF_NAME $k]]
    if {[get_property -quiet IS_${pin}_INVERTED $c] in {1 1'b1} && $v in {0 1}} { set v [expr {!$v}] }
    if {$v ne $want} { return 0 }
  }
  set d {}
  foreach pin {S0 S1} { lappend d [get_pins -quiet -leaf -of_objects [get_nets -quiet -of_objects [get_pins -quiet $c/$pin]] -filter {DIRECTION == OUT}] }
  if {[lindex $d 0] eq "" || [lindex $d 0] ne [lindex $d 1]} { return 0 }
  return [expr {[get_property -quiet IS_S0_INVERTED $c] ne [get_property -quiet IS_S1_INVERTED $c]}]
}

proc _cm_hidden {fh name dir from to nmodes} {
  # the ignored paths from the cells <from> to the cells <to>; returns "" or why the list is not complete
  set limit 20000
  if {[llength $from] == 0 || [llength $to] == 0} { return "" }
  if {[catch {set paths [get_timing_paths -user_ignored -from $from -to $to -nworst $nmodes -max_paths $limit]} err]} { return "failed\t[string map {\n { } \t { }} $err]" }
  set rows [dict create]; set seen [dict create]
  foreach p $paths {
    set ep [get_property ENDPOINT_PIN $p]; set sp [get_property STARTPOINT_PIN $p]
    set ce [get_property ENDPOINT_CLOCK $p]; set cs [get_property STARTPOINT_CLOCK $p]
    if {[dict exists $seen "$ep $cs $ce"]} continue
    dict set seen "$ep $cs $ce" 1
    set c [get_cells -quiet -of_objects [get_pins -quiet $ep]]
    set s [get_cells -quiet -of_objects [get_pins -quiet $sp]]
    set safe 0
    if {$c ne "" && [get_property -quiet ASYNC_REG $c] in {1 TRUE} && ![string match *dest_graysync_ff* $ep]} { set safe 1 }
    if {[_cm_free_select $c $ep]} { set safe 1 }
    if {$s ne "" && [regexp {^RAM(D|S|32|64|128|256|512)} [get_property REF_NAME $s]]} { set safe 1 }
    set k [list $cs $ce [get_property EXCEPTION $p]]
    if {![dict exists $rows $k]} { dict set rows $k [list 0 0 $sp $ep] }
    lassign [dict get $rows $k] ns no es ee
    if {$safe} { incr ns } else { if {$no == 0} { set es $sp; set ee $ep }; incr no }
    dict set rows $k [list $ns $no $es $ee]
  }
  dict for {k v} $rows { puts $fh [join [list HIDDEN $name $dir {*}$k {*}$v] "\t"] }
  if {[llength $paths] >= $limit} { return "cut\tmore than $limit paths" }
  return ""
}
proc clock_mux_dump {out} {
  set fh [open $out w]
  set part [get_property -quiet PART [current_design]]
  set arch [get_property -quiet ARCHITECTURE [get_parts -quiet $part]]
  puts $fh [join [list PART $part $arch [expr {[regexp {^(artix7|kintex7|virtex7|zynq|spartan7|aartix7|azynq|qartix7|qkintex7|qvirtex7|qzynq)$} $arch] ? "7" : "us"}]] "\t"]
  set muxes [get_cells -quiet -hier -filter {IS_PRIMITIVE && (REF_NAME =~ BUFGMUX* || REF_NAME == BUFGCTRL || ORIG_REF_NAME =~ BUFGMUX*)}]
  foreach m $muxes {
    set name [get_property NAME $m]
    set ref [get_property REF_NAME $m]
    set orig [get_property ORIG_REF_NAME $m]
    if {$orig eq ""} { set orig "-" }
    set ins [get_pins -of_objects $m -filter {REF_PIN_NAME == I0 || REF_PIN_NAME == I1}]
    puts $fh [join [list MUX $name $ref $orig [llength $ins]] "\t"]
    foreach p $ins {
      lassign [_cm_driver $p] dc dr
      puts $fh [join [list MUXIN $name [get_property REF_PIN_NAME $p] $dc $dr [_cm_clocks $p]] "\t"]
    }
    set opin0 [get_pins -of_objects $m -filter {REF_PIN_NAME == O}]
    puts $fh [join [list MUXOUT $name [_cm_clocks $opin0]] "\t"]
    foreach ck [get_clocks -quiet -of_objects $opin0] {
      set mc [get_property -quiet MASTER_CLOCK $ck]
      if {$mc eq ""} { set mc "-" }
      puts $fh [join [list MUXOCLK $name [get_property NAME $ck] $mc] "\t"]
    }
    foreach p [get_pins -of_objects $m -filter {DIRECTION == IN && REF_PIN_NAME != I0 && REF_PIN_NAME != I1}] {
      lassign [_cm_driver $p] dc dr
      puts $fh [join [list MUXCTL $name [get_property REF_PIN_NAME $p] [_cm_const $p] $dc $dr] "\t"]
    }
    # registers clocked through this mux, and structural paths between them and registers on other clock trees
    set opin [get_pins -of_objects $m -filter {REF_PIN_NAME == O}]
    set fo [get_cells -quiet [all_fanout -quiet -flat -endpoints_only -only_cells $opin] -filter {IS_SEQUENTIAL}]
    puts $fh [join [list FANOUT $name [llength $fo]] "\t"]
    set foset [dict create]
    foreach c $fo { dict set foset [get_property NAME $c] 1 }
    # registers outside the fanout feeding it (A) and fed by it (C), grouped by their own clocks
    foreach dir {A C} {
      if {$dir eq "A"} {
        set pins [get_pins -quiet -of_objects $fo -filter {DIRECTION == IN && !IS_CLOCK}]
        set other {}
        if {[llength $pins]} { set other [get_cells -quiet [all_fanin -quiet -flat -startpoints_only -only_cells $pins] -filter {IS_SEQUENTIAL}] }
      } else {
        set pins [get_pins -quiet -of_objects $fo -filter {DIRECTION == OUT}]
        set other {}
        if {[llength $pins]} { set other [get_cells -quiet [all_fanout -quiet -flat -endpoints_only -only_cells $pins] -filter {IS_SEQUENTIAL}] }
      }
      set n 0; set ex "-"; set byclk [dict create]; set cells [dict create]
      foreach c $other {
        set cn [get_property NAME $c]
        if {[dict exists $foset $cn]} continue
        incr n
        if {$ex eq "-"} { set ex $cn }
        set ck [_cm_clocks [get_pins -quiet -of_objects $c -filter {IS_CLOCK}]]
        if {![dict exists $byclk $ck]} { dict set byclk $ck [list 0 $cn] }
        dict set byclk $ck [list [expr {[lindex [dict get $byclk $ck] 0] + 1}] [lindex [dict get $byclk $ck] 1]]
        dict lappend cells $ck $c
      }
      puts $fh [join [list INTER $name $dir $n $ex] "\t"]
      dict for {ck v} $byclk { puts $fh [join [list INTERCLK $name $dir $ck [lindex $v 0] [lindex $v 1]] "\t"] }
      # which of those paths the constraints leave out of timing (brief 514)
      set nm [expr {max(1, [llength [get_clocks -quiet -of_objects $opin]])}]
      set scan ""
      dict for {ck cl} $cells {
        if {$dir eq "A"} { set r [_cm_hidden $fh $name $dir $cl $fo $nm] } else { set r [_cm_hidden $fh $name $dir $fo $cl $nm] }
        if {$r ne ""} { set scan $r }
      }
      if {$scan eq ""} { set scan "ok\t-" }
      puts $fh "HIDDENSCAN\t$name\t$dir\t$scan"
    }
  }
  # LUTs whose output reaches a clock pin (directly or through clock buffers). The candidates come from one all_fanin over the clock pins, not one
  # all_fanout for each LUT of the design (brief 514: every build runs this)
  set luts {}
  set ckpins [get_pins -quiet -hier -filter {IS_CLOCK && IS_LEAF}]
  if {[llength $ckpins]} { set luts [get_cells -quiet [all_fanin -quiet -flat -only_cells $ckpins] -filter {IS_PRIMITIVE && REF_NAME =~ LUT*}] }
  foreach l $luts {
    set o [get_pins -of_objects $l -filter {DIRECTION == OUT}]
    set ck [get_pins -quiet [all_fanout -quiet -flat -endpoints_only $o] -filter {IS_CLOCK}]
    if {[llength $ck] > 0} {
      puts $fh [join [list LUTCLK [get_property NAME $l] [get_property REF_NAME $l] [llength $ck] [_cm_clocks $o]] "\t"]
    }
  }
  puts $fh "END"
  close $fh
}
