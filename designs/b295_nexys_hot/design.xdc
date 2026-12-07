## design.xdc: timing-margin sweep harness (brief 295) on the Nexys A7-100T. Pins and IOSTANDARDs are copied from Digilent's master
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

## The heater (brief 295). Its flip-flops are held in the lower half of the die (clock regions X0Y0 to X1Y1) so that they are apart from the circuit under test
## where the placer puts that elsewhere; the circuit under test is not constrained. The heater's own clock (a second MMCM, 300 MHz) is derived by Vivado.
create_pblock pb_heater
add_cells_to_pblock [get_pblocks pb_heater] [get_cells -hierarchical -filter {NAME =~ "u_heater/*"}]
resize_pblock [get_pblocks pb_heater] -add {CLOCKREGION_X0Y0:CLOCKREGION_X1Y1}
## The power estimate must count the heater at its real activity (every flip-flop changes on every clock edge of its bank clock): 100 % toggle rate
## (one transition per clock cycle), static probability 0.5, on the flip-flop outputs.
set_switching_activity -toggle_rate 100.0 -static_probability 0.5 [get_nets -hierarchical -filter {NAME =~ "u_heater/g_bank*q*"}]
