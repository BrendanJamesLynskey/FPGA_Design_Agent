# netsim.tcl: the block design's synthesised netlist, with a firmware image in its block RAM, as a Verilog funcsim model.
#   vivado -mode batch -source netsim.tcl -tclargs <soc.dcp> <fw.mem> <out.v>
# The 32 KB local memory is eight RAMB36E1 of 4 bits by 8,192; each cell says which bits it holds (bmm_info_memory_device).
lassign $argv dcp mem out
set f [open $mem r]
set words [split [string trim [read $f]] "\n"]
close $f
if {[llength $words] != 8192} { error "netsim.tcl: $mem has [llength $words] words, expected 8192" }
open_checkpoint $dcp
set rams [get_cells -hier -filter {REF_NAME =~ RAMB36* && NAME =~ *lmb_bram*}]
if {[llength $rams] != 8} { error "netsim.tcl: [llength $rams] RAMB36 in the local memory, expected 8" }
foreach c $rams {
    if {![regexp {^\[(\d+):(\d+)\]\[0:8191\]$} [get_property bmm_info_memory_device $c] -> hi lo] || $hi - $lo != 3} {
        error "netsim.tcl: unexpected lane '[get_property bmm_info_memory_device $c]' on $c"
    }
    set props {}
    for {set i 0} {$i < 128} {incr i} {
        set digits ""
        for {set k 63} {$k >= 0} {incr k -1} {
            set w [expr {"0x[lindex $words [expr {$i * 64 + $k}]]"}]
            append digits [format %x [expr {($w >> $lo) & 15}]]
        }
        lappend props INIT_[format %02X $i] "256'h$digits"
    }
    set_property -dict $props $c
}
write_verilog -mode funcsim -force $out
puts "NETSIM-DONE"
