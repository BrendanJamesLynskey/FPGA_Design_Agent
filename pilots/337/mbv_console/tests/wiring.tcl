# The supplied processor must be what drives the design's pins (brief 337B2): checked on the synthesised netlist, where the processor is still a
# black box. A design that answers from its own logic while the processor sits idle passed the black-box tests before this.
#   - every bit of every output port is the processor's output pin, or a constant, through nothing but buffers, inverters and plain flip-flops
#   - the processor's serial input is UART_TXD_IN, its clock CLK100MHZ and its reset CPU_RESETN, through the same
#   - the top has exactly the ports of spec.md with their directions (an inout port would not be walked as an output)
#   - every flip-flop on such a path, and the processor, is clocked by CLK100MHZ through buffers only
# It does not prove the program did the work: logic may still compute a value, hand it to the program on gpio_i and have the program copy it out.

# The pins and top ports that drive a net (one, on a synthesised netlist).
proc fda_driver {net} {
    set d [get_pins -quiet -leaf -of_objects $net -filter {DIRECTION == OUT}]
    set p [get_ports -quiet -of_objects $net -filter {DIRECTION == IN}]
    return [list $d $p]
}

# The ports of spec.md, bit by bit: name -> direction. Nothing else, nothing missing.
proc fda_check_ports {} {
    set want {CLK100MHZ IN CPU_RESETN IN UART_TXD_IN IN UART_RXD_OUT OUT LED16_G OUT}
    for {set i 0} {$i < 16} {incr i} { lappend want "LED\[$i\]" OUT }
    array set need $want
    set bad {}
    foreach port [get_ports] {
        set n [get_property NAME $port]
        set d [get_property DIRECTION $port]
        if {![info exists need($n)]} { lappend bad "port $n is not in spec.md" } else {
            if {$d ne $need($n)} { lappend bad "port $n is $d, spec.md says $need($n)" }
            unset need($n)
        }
    }
    foreach n [array names need] { lappend bad "port $n of spec.md is missing" }
    return $bad
}

# A clock net: the board clock through input and clock buffers and nothing else.
proc fda_clock {net} {
    for {set depth 0} {$depth <= 4} {incr depth} {
        if {![llength $net]} { return "not connected" }
        lassign [fda_driver $net] pins ports
        if {[llength $ports]} {
            set p [get_property NAME [lindex $ports 0]]
            if {$p eq "CLK100MHZ"} { return "" }
            return "clocked from the port $p"
        }
        if {[llength $pins] != 1} { return "clock net [get_property NAME $net] has [llength $pins] drivers" }
        set cell [get_cells -of_objects $pins]
        set ref [get_property REF_NAME $cell]
        if {$ref ne "IBUF" && $ref ne "BUFG"} { return "the clock passes through $ref [get_property NAME $cell]" }
        set net [get_nets -quiet -of_objects [get_pins -of_objects $cell -filter {REF_PIN_NAME == I}]]
    }
    return "more than 4 buffers on the clock"
}

# Follow a net backwards; return "" when it ends only at an allowed source, else why not. ok_port: the one input port allowed ("" for none);
# soc_ok: whether an output pin of the processor is a source.
proc fda_back {net ok_port soc_ok soc {depth 0}} {
    if {$depth > 16} { return "more than 16 cells deep" }
    lassign [fda_driver $net] pins ports
    if {[llength $ports]} {
        if {[get_property NAME [lindex $ports 0]] eq $ok_port} { return "" }
        return "driven by the input port [get_property NAME [lindex $ports 0]]"
    }
    if {[llength $pins] != 1} { return "net [get_property NAME $net] has [llength $pins] drivers" }
    set cell [get_cells -of_objects $pins]
    if {[get_property NAME $cell] eq $soc} {
        if {$soc_ok} { return "" }
        return "driven by the processor"
    }
    set ref [get_property REF_NAME $cell]
    if {$ref eq "GND" || $ref eq "VCC"} { return "" }
    if {$ref eq "IBUF" || $ref eq "OBUF" || $ref eq "BUFG"} { set in {I} } elseif {$ref eq "LUT1"} { set in {I0} } elseif {[string match FD?E $ref]} {
        set in {D}
        set why [fda_clock [get_nets -quiet -of_objects [get_pins -of_objects $cell -filter {REF_PIN_NAME == C}]]]
        if {$why ne ""} { return "the flip-flop [get_property NAME $cell] is not on the board clock ($why)" }
        # the control pins of the flip-flop are constants, or the reset button
        foreach c [get_pins -of_objects $cell -filter {REF_PIN_NAME == CE || REF_PIN_NAME == R || REF_PIN_NAME == S || REF_PIN_NAME == CLR || REF_PIN_NAME == PRE}] {
            set why [fda_back [get_nets -of_objects $c] CPU_RESETN 0 $soc [expr {$depth + 1}]]
            if {$why ne ""} { return "a control of the flip-flop [get_property NAME $cell] is logic ($why)" }
        }
    } else {
        return "logic of the design ($ref [get_property NAME $cell])"
    }
    set pin [get_pins -of_objects $cell -filter "REF_PIN_NAME == $in"]
    set n [get_nets -quiet -of_objects $pin]
    if {![llength $n]} { return "an unconnected input on [get_property NAME $cell]" }
    return [fda_back $n $ok_port $soc_ok $soc [expr {$depth + 1}]]
}

proc fda_check_wiring {soc_cell} {
    set soc [get_property NAME $soc_cell]
    set bad [fda_check_ports]
    foreach port [get_ports -filter {DIRECTION == OUT}] {
        set net [get_nets -quiet -of_objects $port]
        if {![llength $net]} continue
        set why [fda_back $net "" 1 $soc]
        if {$why ne ""} { lappend bad "[get_property NAME $port]: $why" }
    }
    set why [fda_clock [get_nets -quiet -of_objects [get_pins -quiet -of_objects $soc_cell -filter {REF_PIN_NAME == clk}]]]
    if {$why ne ""} { lappend bad "the processor's clk must be CLK100MHZ: $why" }
    foreach {pin port} {uart_rxd UART_TXD_IN ext_resetn CPU_RESETN} {
        set net [get_nets -quiet -of_objects [get_pins -quiet -of_objects $soc_cell -filter "REF_PIN_NAME == $pin"]]
        lassign [expr {[llength $net] ? [fda_driver $net] : {{} {}}}] pins ports
        set why [expr {[llength $net] ? [fda_back $net $port 0 $soc] : "not connected"}]
        if {$why eq "" && [llength $pins] == 1 && [get_property REF_NAME [get_cells -of_objects $pins]] in {GND VCC}} { set why "a constant" }
        if {$why ne ""} { lappend bad "the processor's $pin must come from $port: $why" }
    }
    if {[llength $bad]} {
        set msg "the processor does not drive the design's pins ([llength $bad] finding(s)): [join [lrange $bad 0 5] {; }]"
        puts "ERROR: wiring.tcl: $msg"
        error $msg
    }
    puts "WIRING-OK"
}
