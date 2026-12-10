## design.xdc: registered-pair sweep harness (brief 296) on the Nexys A7-100T. Pins and IOSTANDARDs are copied from Digilent's master
## XDC (boards/nexys_a7_100t/Nexys-A7-100T-Master.xdc, MIT), as in the brief-293 harness; only the pins this design uses are here.

## Clock: 100 MHz oscillator. The MMCM's output clock is derived from it by Vivado and timed as a related clock; the only
## paths between the two clocks run through XPM clock-domain-crossing macros, which bring their own exceptions.
set_property -dict { PACKAGE_PIN E3    IOSTANDARD LVCMOS33 } [get_ports { CLK100MHZ }];
create_clock -add -name sys_clk_pin -period 10.00 -waveform {0 5} [get_ports { CLK100MHZ }];

## Reset button (active low)
set_property -dict { PACKAGE_PIN C12   IOSTANDARD LVCMOS33 } [get_ports { CPU_RESETN }];

## USB-UART (names from the host's side: the FPGA receives on UART_TXD_IN)
set_property -dict { PACKAGE_PIN C4    IOSTANDARD LVCMOS33 } [get_ports { UART_TXD_IN }];
set_property -dict { PACKAGE_PIN D4    IOSTANDARD LVCMOS33 } [get_ports { UART_RXD_OUT }];

## Configuration bank voltage (Nexys A7: CFGBVS tied to VCCO = 3.3 V)
set_property CFGBVS VCCO [current_design];
set_property CONFIG_VOLTAGE 3.3 [current_design];
set_property BITSTREAM.GENERAL.COMPRESS TRUE [current_design];

## Asynchronous inputs: CPU_RESETN goes through reset_sync.sv (and, with the MMCM's lock, a second one on the test clock),
## UART RX through two ASYNC_REG flops in the shell. A zero input delay marks them constrained for check_timing; the false
## paths on them come from the flow's own constraints for the board's slow ports (boards/nexys_a7_100t/board.yaml).
set async_in [get_ports {CPU_RESETN UART_TXD_IN}]
set_input_delay -clock sys_clk_pin 0.000 $async_in

## Slow output: UART TX changes every 868 clocks and nothing samples it against sys_clk_pin (its false path is the flow's, too).
set slow_out [get_ports {UART_RXD_OUT}]
set_output_delay -clock sys_clk_pin 0.000 $slow_out
