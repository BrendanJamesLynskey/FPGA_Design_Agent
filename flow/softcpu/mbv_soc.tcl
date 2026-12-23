# The supplied soft-processor system (briefs 337A, 337B1): a block design built from nothing by this script, owned by the
# maintainers. Sourced by flow/softcpu/synth.tcl after the variables of params.tcl (generated from build.yaml soc by
# flow/softcpu/config.py, numbers only). MicroBlaze V (RV32IM) with block RAM on the local memory buses, and on AXI4-Lite:
# output GPIO, optional input GPIO, a UART Lite (8N1), an interrupt controller and an optional timer.
set bd fda_mbv_bd
create_bd_design $bd

create_bd_port -dir I -type clk -freq_hz $soc_clock_hz clk
create_bd_port -dir I -type rst ext_resetn
set_property CONFIG.POLARITY ACTIVE_LOW [get_bd_ports ext_resetn]
create_bd_port -dir I uart_rxd
create_bd_port -dir O uart_txd
create_bd_port -dir O -from [expr {$soc_gpio_out_bits - 1}] -to 0 gpio_o
if {$soc_gpio2_out_bits} { create_bd_port -dir O -from [expr {$soc_gpio2_out_bits - 1}] -to 0 gpio2_o }
if {$soc_gpio_in_bits}   { create_bd_port -dir I -from [expr {$soc_gpio_in_bits - 1}] -to 0 gpio_i }

set mb [create_bd_cell -type ip -vlnv xilinx.com:ip:microblaze_riscv:1.0 mb]
set_property -dict [list CONFIG.C_USE_MULDIV {1} CONFIG.C_USE_BARREL {1} CONFIG.C_D_AXI {1}] $mb
# the local memory (LMB buses, two BRAM controllers, one dual-port RAM) comes from the vendor's block automation
apply_bd_automation -rule xilinx.com:bd_rule:microblaze_riscv -config [list local_mem "${soc_memory_kb}KB" ecc {None} cache {None} \
    debug_module {None} axi_periph {Disabled} axi_intc {0} preset {None} clk "/clk ([expr {$soc_clock_hz / 1000000}] MHz)"] $mb

# reset: asynchronous assert from the button, released on the clock
set rst [get_bd_cells -filter {VLNV =~ *proc_sys_reset*}]
if {$rst eq ""} { set rst [create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset:5.0 rst] }
foreach p [list $rst/ext_reset_in] { foreach n [get_bd_nets -quiet -of_objects [get_bd_pins $p]] { delete_bd_objs $n } }
connect_bd_net [get_bd_ports ext_resetn] [get_bd_pins $rst/ext_reset_in]

# the peripherals present, in the order of the crossbar's ports
set periph {gpio_out S_AXI}
if {$soc_gpio_in_bits} { lappend periph gpio_in S_AXI }
lappend periph uart S_AXI
if {$soc_timer} { lappend periph timer S_AXI }
lappend periph intc s_axi
set n_mi [expr {[llength $periph] / 2}]

set xbar [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_interconnect:2.1 xbar]
set_property -dict [list CONFIG.NUM_SI 1 CONFIG.NUM_MI $n_mi] $xbar
set clks {ACLK S00_ACLK}
set rsts {ARESETN S00_ARESETN}
for {set i 0} {$i < $n_mi} {incr i} { lappend clks [format M%02d_ACLK $i]; lappend rsts [format M%02d_ARESETN $i] }
foreach p $clks { connect_bd_net [get_bd_ports clk] [get_bd_pins xbar/$p] }
foreach p $rsts { connect_bd_net [get_bd_pins $rst/peripheral_aresetn] [get_bd_pins xbar/$p] }
connect_bd_intf_net [get_bd_intf_pins mb/M_AXI_DP] [get_bd_intf_pins xbar/S00_AXI]

set gpio_out [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_gpio:2.0 gpio_out]
set_property -dict [list CONFIG.C_GPIO_WIDTH $soc_gpio_out_bits CONFIG.C_ALL_OUTPUTS 1] $gpio_out
if {$soc_gpio2_out_bits} {
    set_property -dict [list CONFIG.C_IS_DUAL 1 CONFIG.C_GPIO2_WIDTH $soc_gpio2_out_bits CONFIG.C_ALL_OUTPUTS_2 1] $gpio_out
}
if {$soc_gpio_in_bits} {
    set gpio_in [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_gpio:2.0 gpio_in]
    set_property -dict [list CONFIG.C_GPIO_WIDTH $soc_gpio_in_bits CONFIG.C_ALL_INPUTS 1] $gpio_in
}
set uart [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_uartlite:2.0 uart]
set_property -dict [list CONFIG.C_BAUDRATE $soc_uart_baud CONFIG.C_DATA_BITS 8 CONFIG.PARITY No_Parity] $uart
if {$soc_timer} { set timer [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_timer:2.0 timer] }
set intc [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_intc:4.1 intc]
set_property -dict {CONFIG.C_HAS_FAST 0} $intc

set i 0
foreach {cell intf} $periph {
    connect_bd_intf_net [get_bd_intf_pins xbar/[format M%02d_AXI $i]] [get_bd_intf_pins $cell/$intf]
    connect_bd_net [get_bd_ports clk] [get_bd_pins $cell/s_axi_aclk]
    connect_bd_net [get_bd_pins $rst/peripheral_aresetn] [get_bd_pins $cell/s_axi_aresetn]
    incr i
}

# interrupts: the timer (level) first when present, then the UART (edge); flow/softcpu/config.py irqs() says the same
set concat [create_bd_cell -type inline_hdl -vlnv xilinx.com:inline_hdl:ilconcat:1.0 irq_concat]
set_property CONFIG.NUM_PORTS [expr {$soc_timer ? 2 : 1}] $concat
set uart_irq In0
if {$soc_timer} {
    connect_bd_net [get_bd_pins timer/interrupt] [get_bd_pins irq_concat/In0]
    set uart_irq In1
}
connect_bd_net [get_bd_pins uart/interrupt] [get_bd_pins irq_concat/$uart_irq]
connect_bd_net [get_bd_pins irq_concat/dout] [get_bd_pins intc/intr]
connect_bd_intf_net [get_bd_intf_pins intc/interrupt] [get_bd_intf_pins mb/INTERRUPT]

connect_bd_net [get_bd_ports uart_rxd] [get_bd_pins uart/rx]
connect_bd_net [get_bd_pins uart/tx] [get_bd_ports uart_txd]
connect_bd_net [get_bd_pins gpio_out/gpio_io_o] [get_bd_ports gpio_o]
if {$soc_gpio2_out_bits} { connect_bd_net [get_bd_pins gpio_out/gpio2_io_o] [get_bd_ports gpio2_o] }
if {$soc_gpio_in_bits}   { connect_bd_net [get_bd_ports gpio_i] [get_bd_pins gpio_in/gpio_io_i] }

# the address map of flow/softcpu/config.py (the C header and the interface sheet are written from the same values)
foreach {cell intf} $periph {
    assign_bd_address -offset [set soc_base_$cell] -range 64K [get_bd_addr_segs $cell/$intf/Reg]
}
assign_bd_address
validate_bd_design
save_bd_design
foreach s [get_bd_addr_segs] { puts "SOC-SEG $s [get_property -quiet offset $s] [get_property -quiet range $s]" }
puts "SOC-CPU USE_INTERRUPT=[get_property CONFIG.C_USE_INTERRUPT $mb] MULDIV=[get_property CONFIG.C_USE_MULDIV $mb] COMPRESSION=[get_property CONFIG.C_USE_COMPRESSION $mb] BASE_VECTORS=[get_property CONFIG.C_BASE_VECTORS $mb]"
