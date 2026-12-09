## build b306_pt_F_a: arm F: registers packed into the pad logic (IOB TRUE), DRIVE 12, SLEW FAST, pin K1 (Pmod JC1, bank 35), 182.857 MHz
## the pad port is named JA1 in the RTL; in this build it is on K1 (bank 35): master XDC JC[1], IO_L23N_T3_35. The Pmod is not populated and nothing else drives it.
## design.xdc: real-pin loop harness (brief 304) on the Nexys A7-100T. Pins and IOSTANDARDs are copied from Digilent's master
## XDC (boards/nexys_a7_100t/Nexys-A7-100T-Master.xdc, MIT), as in the brief-293 harness; only the pins this design uses are here. The JA1 pad lines (pin, drive, slew and the loop's I/O delays) are
## added per build by results/304_boundary_real_pin/builds.py; the tracked default build below has the pin, LVCMOS33, DRIVE 4 and SLOW slew.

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

## Pad: Pmod JA pin 1 (master XDC: JA[1], pin C17, bank 15, 3.3 V). The Pmod connector is not populated (owner, 2026-12-08), so the pad has no load but the
## board's own trace; the output buffer drives it and the input buffer reads it back. Nothing else drives it; no switch is read.
set_property -dict { PACKAGE_PIN K1   IOSTANDARD LVCMOS33   DRIVE 12   SLEW FAST } [get_ports { JA1 }];

## Loop timing (the build's own period T, here 5.469 ns for this build): the loop is fabric register -> output buffer -> pad -> input buffer
## -> fabric register on the test clock, one clock period. The tool times it in two halves, so each side is given half of the period as the other side's data
## valid delay (tCO + trace + buffer of the far side): the output delay is the input side's budget, the input delay the output side's. The two port slacks then add to the loop's slack
## (loop slack = output slack + input slack). The pad's trace is taken as zero: it is a few millimetres on an unpopulated header. Hold: zero min delays.
set_output_delay -clock [get_clocks -of_objects [get_pins u_mmcm/CLKOUT0]] -max 2.734 [get_ports { JA1 }]
set_output_delay -clock [get_clocks -of_objects [get_pins u_mmcm/CLKOUT0]] -min 0.000 [get_ports { JA1 }]
set_input_delay  -clock [get_clocks -of_objects [get_pins u_mmcm/CLKOUT0]] -max 2.734 [get_ports { JA1 }]
set_input_delay  -clock [get_clocks -of_objects [get_pins u_mmcm/CLKOUT0]] -min 0.000 [get_ports { JA1 }]
