# The soft-processor system of the reference design (brief 337A): a block design built from nothing by this script.
# Sourced inside a project (ref/soc.tcl). MicroBlaze V (RV32IM) with 32 KB of block RAM on the local memory buses, and on
# AXI4-Lite: two GPIOs, a UART Lite at 115200 8N1, a timer and an interrupt controller.
set bd mbv_soc
create_bd_design $bd

create_bd_port -dir I -type clk -freq_hz 100000000 clk
create_bd_port -dir I -type rst ext_resetn
set_property CONFIG.POLARITY ACTIVE_LOW [get_bd_ports ext_resetn]
create_bd_port -dir I uart_rxd
create_bd_port -dir O uart_txd
create_bd_port -dir O -from 15 -to 0 led
create_bd_port -dir O -from 0 -to 0 heartbeat
create_bd_port -dir I -from 15 -to 0 heartbeat_ms

set mb [create_bd_cell -type ip -vlnv xilinx.com:ip:microblaze_riscv:1.0 mb]
set_property -dict [list CONFIG.C_USE_MULDIV {1} CONFIG.C_USE_BARREL {1} CONFIG.C_D_AXI {1}] $mb
# the local memory (LMB buses, two BRAM controllers, one dual-port RAM) comes from the vendor's block automation
apply_bd_automation -rule xilinx.com:bd_rule:microblaze_riscv -config {local_mem {32KB} ecc {None} cache {None} debug_module {None} axi_periph {Disabled} axi_intc {0} preset {None} clk {/clk (100 MHz)}} $mb

# reset: asynchronous assert from the button, released on the clock
set rst [get_bd_cells -filter {VLNV =~ *proc_sys_reset*}]
if {$rst eq ""} { set rst [create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset:5.0 rst] }
foreach p [list $rst/ext_reset_in] { foreach n [get_bd_nets -quiet -of_objects [get_bd_pins $p]] { delete_bd_objs $n } }
connect_bd_net [get_bd_ports ext_resetn] [get_bd_pins $rst/ext_reset_in]

set xbar [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_interconnect:2.1 xbar]
set_property -dict {CONFIG.NUM_SI 1 CONFIG.NUM_MI 5} $xbar
foreach p {ACLK S00_ACLK M00_ACLK M01_ACLK M02_ACLK M03_ACLK M04_ACLK} { connect_bd_net [get_bd_ports clk] [get_bd_pins xbar/$p] }
foreach p {ARESETN S00_ARESETN M00_ARESETN M01_ARESETN M02_ARESETN M03_ARESETN M04_ARESETN} {
    connect_bd_net [get_bd_pins $rst/peripheral_aresetn] [get_bd_pins xbar/$p]
}
connect_bd_intf_net [get_bd_intf_pins mb/M_AXI_DP] [get_bd_intf_pins xbar/S00_AXI]

set gpio_out [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_gpio:2.0 gpio_out]
set_property -dict {CONFIG.C_GPIO_WIDTH 16 CONFIG.C_ALL_OUTPUTS 1 CONFIG.C_IS_DUAL 1 CONFIG.C_GPIO2_WIDTH 1 CONFIG.C_ALL_OUTPUTS_2 1} $gpio_out
set gpio_cfg [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_gpio:2.0 gpio_cfg]
set_property -dict {CONFIG.C_GPIO_WIDTH 16 CONFIG.C_ALL_INPUTS 1} $gpio_cfg
set uart [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_uartlite:2.0 uart]
set_property -dict {CONFIG.C_BAUDRATE 115200 CONFIG.C_DATA_BITS 8 CONFIG.PARITY No_Parity} $uart
set timer [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_timer:2.0 timer]
set intc [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_intc:4.1 intc]
set_property -dict {CONFIG.C_HAS_FAST 0} $intc

set i 0
foreach {cell intf} {gpio_out S_AXI gpio_cfg S_AXI uart S_AXI timer S_AXI intc s_axi} {
    connect_bd_intf_net [get_bd_intf_pins xbar/M0${i}_AXI] [get_bd_intf_pins $cell/$intf]
    connect_bd_net [get_bd_ports clk] [get_bd_pins $cell/s_axi_aclk]
    connect_bd_net [get_bd_pins $rst/peripheral_aresetn] [get_bd_pins $cell/s_axi_aresetn]
    incr i
}

# interrupts: input 0 the timer (level), input 1 the UART (edge)
set concat [create_bd_cell -type inline_hdl -vlnv xilinx.com:inline_hdl:ilconcat:1.0 irq_concat]
set_property CONFIG.NUM_PORTS 2 $concat
connect_bd_net [get_bd_pins timer/interrupt] [get_bd_pins irq_concat/In0]
connect_bd_net [get_bd_pins uart/interrupt] [get_bd_pins irq_concat/In1]
connect_bd_net [get_bd_pins irq_concat/dout] [get_bd_pins intc/intr]
connect_bd_intf_net [get_bd_intf_pins intc/interrupt] [get_bd_intf_pins mb/INTERRUPT]

connect_bd_net [get_bd_ports uart_rxd] [get_bd_pins uart/rx]
connect_bd_net [get_bd_pins uart/tx] [get_bd_ports uart_txd]
connect_bd_net [get_bd_pins gpio_out/gpio_io_o] [get_bd_ports led]
connect_bd_net [get_bd_pins gpio_out/gpio2_io_o] [get_bd_ports heartbeat]
connect_bd_net [get_bd_ports heartbeat_ms] [get_bd_pins gpio_cfg/gpio_io_i]

# the address map the firmware (fw/main.c) is written for
foreach {seg base} {gpio_out/S_AXI/Reg 0x40000000 gpio_cfg/S_AXI/Reg 0x40010000 uart/S_AXI/Reg 0x40600000 timer/S_AXI/Reg 0x41C00000 intc/S_AXI/Reg 0x41200000} {
    assign_bd_address -offset $base -range 64K [get_bd_addr_segs $seg]
}
assign_bd_address
validate_bd_design
save_bd_design
foreach s [get_bd_addr_segs] { puts "SOC-SEG $s [get_property -quiet offset $s] [get_property -quiet range $s]" }
puts "SOC-CPU USE_INTERRUPT=[get_property CONFIG.C_USE_INTERRUPT $mb] MULDIV=[get_property CONFIG.C_USE_MULDIV $mb] COMPRESSION=[get_property CONFIG.C_USE_COMPRESSION $mb]"
