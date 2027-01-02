# cdc_paths.tcl: every register-to-register path whose launch and capture clocks are asynchronous, from the synthesised
# netlist (brief 16, V-level CDC gate, part 1). flow/cdc_structure.py classifies the rows; flow/gates.py reads the result.
#
#   source flow/cdc_paths.tcl ; cdc_dump_paths <file>        (a synthesised or implemented design must be open)
#
# One line per capture pin of a flip-flop whose startpoints include a flip-flop or RAM on an asynchronous clock:
#   PATH|<capture cell>|<ref>|<pin>|<capture clock>|<ASYNC_REG>|<source cell>|<source ref>|<source clock>|<n startpoints>
#       |<chain>|<q loads>|<sinks>
# chain = flip-flops in a row on the same clock with ASYNC_REG, each driving only the next one, from the capture cell
# (>= 2 is a synchroniser); q loads = loads of the capture cell's Q; sinks = capture endpoints (flip-flop D pins) the last
# stage of the chain reaches through combinational logic, at most 24. Two clocks are asynchronous when their primary clocks
# differ (a generated clock follows its master). Costs one all_fanin per capture pin: a design with one clock writes only
# its header.

# brief 531: for a D pin that two or more registers ``name[word][bit]`` of another clock reach (a FIFO store made of registers), one more line:
# STORE|<capture cell>|D|<store>|<registers of the store>|<other crossing registers>|<crossing paths with set_max_delay -datapath_only>|<own-clock registers that
#       choose or enable it>        (-1 for the bounded paths: more than 256 registers, not looked at)
# WRITE|<store>|<registers>     the counting registers (their own output is in their D's logic) that reach the clock enables of the store: its write address
# LAUNCH|<register>|<registers>  for each register that launches into a first ASYNC_REG stage, when the design has a store: the registers its D is made from
# and the header line "# stores v1" in every file that looked for them.

proc cdc_store_of {name} {
    if {[regexp {^(.*?[^\]])((?:\[[^\[\]]+\])+)$} $name -> st idx] && [regexp -all {\[} $idx] >= 2} { return $st }
    return ""
}

proc cdc_made_from {cell pn} {
    set p [get_pins -quiet -of_objects $cell -filter "REF_PIN_NAME == $pn"]
    if {$p eq ""} { return {} }
    set out {}
    foreach s [get_cells -quiet -of_objects [all_fanin -quiet -startpoints_only -flat $p]] { lappend out [get_property NAME $s] }
    return $out
}

proc cdc_store_writers {f stores launchers} {
    dict for {store cells} $stores {
        set addr {}
        foreach c [lsort -unique $cells] {
            foreach s [cdc_made_from [get_cells -quiet $c] CE] { dict set seen $s 1 }
        }
        if {[info exists seen]} {
            foreach s [dict keys $seen] { if {$s in [cdc_made_from [get_cells -quiet $s] D]} { lappend addr $s } }
            unset seen
        }
        puts $f "WRITE|$store|[join $addr ,]"
    }
    if {[dict size $stores]} {
        foreach s [lsort -unique $launchers] { puts $f "LAUNCH|$s|[join [cdc_made_from [get_cells -quiet $s] D] ,]" }
    }
}

proc cdc_store_line {f c p cross own} {
    set n [dict create]
    foreach x $cross {
        set st [cdc_store_of [get_property NAME [lindex $x 0]]]
        if {$st ne ""} { dict incr n $st }
    }
    set store [cdc_store_of [get_property NAME [lindex [lindex $cross 0] 0]]]
    if {$store eq "" || [dict get $n $store] < 2} { return }
    set bounded 0
    if {[llength $cross] > 256} { set bounded -1 } else {
        foreach x $cross {
            set tp [lindex [get_timing_paths -quiet -from [lindex $x 0] -to $p -max_paths 1 -nworst 1] 0]
            if {$tp ne "" && [string match "*-datapath_only*" [get_property -quiet EXCEPTION $tp]]} { incr bounded }
        }
    }
    set ce [get_pins -quiet -of_objects $c -filter {REF_PIN_NAME == CE}]
    if {$ce ne ""} {
        foreach s [get_cells -quiet -of_objects [all_fanin -quiet -startpoints_only -flat $ce]] {
            if {[cdc_cell_clock $s] ne "" && [cdc_root_clock [cdc_cell_clock $s]] eq [cdc_root_clock [cdc_cell_clock $c]]} { lappend own [get_property NAME $s] }
        }
    }
    set k [dict get $n $store]
    upvar 1 cdc_stores stores
    foreach x $cross {
        set nm [get_property NAME [lindex $x 0]]
        if {[cdc_store_of $nm] eq $store} { dict lappend stores $store $nm }
    }
    puts $f "STORE|[get_property NAME $c]|D|$store|$k|[expr {[llength $cross] - $k}]|$bounded|[join [lsort -unique $own] ,]"
}

proc cdc_root_clock {c} {
    set c [get_clocks -quiet $c]
    set n 0
    while {[get_property IS_GENERATED $c] && $n < 20} {
        set m [get_property MASTER_CLOCK $c]
        if {$m eq ""} { break }
        set c [get_clocks -quiet $m]
        if {$c eq ""} { break }
        incr n
    }
    return [get_property NAME $c]
}

proc cdc_cell_clock {cell} {
    set cp [get_pins -quiet -of_objects $cell -filter {REF_PIN_NAME == C || REF_PIN_NAME == CLK || REF_PIN_NAME == WCLK}]
    if {$cp eq ""} { return "" }
    set c [get_clocks -quiet -of_objects [lindex $cp 0]]
    if {$c eq ""} { return "" }
    return [lindex $c 0]
}

proc cdc_q_loads {cell} {
    set q [get_pins -quiet -of_objects $cell -filter {REF_PIN_NAME == Q}]
    if {$q eq ""} { return {} }
    set net [get_nets -quiet -of_objects $q]
    if {$net eq ""} { return {} }
    return [get_pins -quiet -of_objects $net -leaf -filter {DIRECTION == IN}]
}

proc cdc_dump_paths {file} {
    set f [open $file w]
    puts $f "# cdc_paths v1"
    puts $f "# stores v1"
    set clocks [get_clocks -quiet]
    foreach c $clocks {
        puts $f "CLOCK|[get_property NAME $c]|[get_property PERIOD $c]|[cdc_root_clock $c]"
    }
    set roots [lsort -unique [lmap c $clocks { cdc_root_clock $c }]]
    if {[llength $roots] < 2} { puts $f "# one primary clock: no asynchronous crossing"; puts $f "# end"; close $f; return }
    set cdc_stores [dict create]
    set launchers {}
    set flops [get_cells -quiet -hierarchical -filter {IS_PRIMITIVE && IS_SEQUENTIAL && REF_NAME =~ FD*}]
    foreach c $flops {
        set dclk [cdc_cell_clock $c]
        if {$dclk eq ""} { continue }
        set droot [cdc_root_clock $dclk]
        set ar [get_property ASYNC_REG $c]
        foreach pn {D CE R S CLR PRE} {
            set rc [catch {
            set p [get_pins -quiet -of_objects $c -filter "REF_PIN_NAME == $pn"]
            if {$p eq ""} { continue }
            set sps [all_fanin -quiet -startpoints_only -flat $p]
            if {$sps eq ""} { continue }
            set scells [get_cells -quiet -of_objects $sps]
            set cross {}
            set own {}
            foreach sc $scells {
                set sclk [cdc_cell_clock $sc]
                if {$sclk eq ""} { continue }
                if {[cdc_root_clock $sclk] ne $droot} { lappend cross [list $sc $sclk] } else { lappend own [get_property NAME $sc] }
            }
            if {$cross eq ""} { continue }
            # the synchroniser chain behind this capture cell
            set chain 0
            set cur $c
            set loads [cdc_q_loads $c]
            set nloads [llength $loads]
            while {$chain < 8} {
                if {[get_property REF_NAME $cur] ni {FDRE FDSE FDCE FDPE}} { break }
                if {[get_property ASYNC_REG $cur] ne "1" && [get_property ASYNC_REG $cur] ne "TRUE"} { break }
                incr chain
                set ld [cdc_q_loads $cur]
                if {[llength $ld] != 1} { break }
                set nx [get_cells -quiet -of_objects [lindex $ld 0]]
                if {$nx eq "" || [get_property REF_NAME $nx] ni {FDRE FDSE FDCE FDPE} || [lindex [get_pins -of_objects $nx -filter {REF_PIN_NAME == D}] 0] ne [lindex $ld 0]} { break }
                if {[cdc_cell_clock $nx] ne $dclk} { break }
                set cur $nx
            }
            set sinks {}
            set lq [get_pins -quiet -of_objects $cur -filter {REF_PIN_NAME == Q}]
            if {$lq ne ""} {
                foreach e [lrange [all_fanout -quiet -endpoints_only -flat $lq] 0 23] {
                    set ec [get_cells -quiet -of_objects $e]
                    if {$ec ne ""} { lappend sinks [get_property NAME $ec] }
                }
            }
            lassign [lindex $cross 0] sc sclk
            puts $f "PATH|[get_property NAME $c]|[get_property REF_NAME $c]|$pn|$dclk|$ar|[get_property NAME $sc]|[get_property REF_NAME $sc]|$sclk|[llength $scells]|$chain|$nloads|[join $sinks ,]"
            if {$pn eq "D" && $chain >= 1} { lappend launchers [get_property NAME $sc] }
            if {$pn eq "D" && [llength $cross] > 1} { cdc_store_line $f $c $p $cross $own }
            } err]
            if {$rc == 1} { puts $f "ERROR|[get_property NAME $c]|$pn|[string map {\n { }} $err]" }
        }
    }
    if {[catch { cdc_store_writers $f $cdc_stores $launchers } err]} { puts $f "ERROR|store writers||[string map {\n { } | /} $err]" }
    # brief 140: the exception each XPM handshake and Gray instance really has, read from the timing exceptions (report_exceptions -from its
    # first launch cell), one line per instance: XEXC|<instance>|<exception as report_cdc names it>. When AMD's own scoped XPM constraint
    # files are applied (dbg_xvc) AMD's CDC-15 waiver for the macro removes its rows from report_cdc, so the exception cannot be read there;
    # flow/cdc_structure.py takes it from these lines when report_cdc has no row for the crossing.
    foreach pat {*dest_hsdata_ff_reg?0? *dest_graysync_ff_reg?0?*} {
        foreach c [get_cells -quiet -hierarchical -filter "IS_PRIMITIVE && NAME =~ $pat"] {
            set nm [get_property NAME $c]
            set inst [string range $nm 0 [expr {[string first /dest_ $nm] - 1}]]
            if {[info exists seen_x($inst)]} { continue }
            set seen_x($inst) 1
            set dp [lindex [get_pins -quiet -of_objects $c -filter {REF_PIN_NAME == D}] 0]
            if {$dp eq ""} { continue }
            # by the launch cell: AMD's scoped rows are listed for report_exceptions -from, not for -to (measured on dbg_xvc, Vivado 2026.1)
            set sp [get_cells -quiet -of_objects [all_fanin -quiet -startpoints_only -flat $dp]]
            if {[llength $sp] == 0} { continue }
            if {[catch {report_exceptions -from [lindex $sp 0] -return_string} rep]} { continue }
            if {[regexp {max_dpo=} $rep]} { puts $f "XEXC|$inst|Max Delay Datapath Only" }
        }
    }
    puts $f "# end"
    close $f
}
