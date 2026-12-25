# fda_load_bram <words file>: put a program image (one 32-bit word per line, the whole memory) into the block RAM of the supplied
# system's linked netlist, for a netlist simulation (the bitstream gets it from updatemem instead). Each RAMB36 says which bits of
# the word and which word addresses it holds (bmm_info_memory_device "[hi:lo][first:last]").
proc fda_load_bram {words_file} {
    set f [open $words_file r]
    set words [split [string trim [read $f]] "\n"]
    close $f
    set rams [get_cells -quiet -hier -filter {REF_NAME =~ RAMB36* && NAME =~ *lmb_bram*}]
    if {![llength $rams]} { error "fda_load_bram: no local memory RAMB36 in the netlist" }
    set bits 0
    foreach c $rams {
        set info [get_property bmm_info_memory_device $c]
        if {![regexp {^\[(\d+):(\d+)\]\[(\d+):(\d+)\]$} $info -> hi lo first last]} { error "fda_load_bram: unexpected lane '$info' on $c" }
        set w [expr {$hi - $lo + 1}]
        if {$w ni {1 2 4 8}} { error "fda_load_bram: a lane of $w bits on $c is not supported" }
        set per [expr {256 / $w}]
        set depth [expr {$last - $first + 1}]
        if {$depth * $w > 32768} { error "fda_load_bram: $c claims more bits than a RAMB36 holds" }
        set props {}
        for {set i 0} {$i * $per < $depth} {incr i} {
            set v 0
            for {set k 0} {$k < $per} {incr k} {
                set a [expr {$first + $i * $per + $k}]
                if {$a < [llength $words]} {
                    set field [expr {(("0x[lindex $words $a]" + 0) >> $lo) & ((1 << $w) - 1)}]
                    set v [expr {$v | ($field << ($k * $w))}]
                }
            }
            lappend props INIT_[format %02X $i] "256'h[format %064llx $v]"
        }
        set_property -dict $props $c
        incr bits [expr {$depth * $w}]
    }
    if {$bits != [llength $words] * 32} { error "fda_load_bram: the RAMs hold $bits bits, the image has [expr {[llength $words] * 32}]" }
}
