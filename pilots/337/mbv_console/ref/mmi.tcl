# mmi.tcl <build dir>: the memory map of the routed design's block RAM (write_mem_info), then updatemem puts the firmware
# (build/fw/fw.elf) into the flow's bitstream: build/mbv_console.bit. The block RAM has no contents until this step.
lassign $argv b
open_checkpoint $b/base/post_route.dcp
write_mem_info -force $b/mbv_console.mmi
set f [open $b/mbv_console.mmi r]
set mmi [read $f]
close $f
if {![regexp {<Processor Endianness="\w+" InstPath="([^"]+)"} $mmi -> proc]} { error "mmi.tcl: the memory map names no processor" }
close_design
puts [exec updatemem -force -meminfo $b/mbv_console.mmi -data $b/fw/fw.elf -bit $b/base/mbv_console_top.bit -proc $proc -out $b/mbv_console.bit]
puts "MMI-DONE proc $proc"
