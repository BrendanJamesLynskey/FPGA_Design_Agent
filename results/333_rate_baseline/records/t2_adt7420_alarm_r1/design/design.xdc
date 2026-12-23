## design.xdc: pins from the board's master XDC (board_constraints); timing lines appended below.

set_property -dict { PACKAGE_PIN E3   IOSTANDARD LVCMOS33 } [get_ports { CLK100MHZ }];  # CLK100MHZ
create_clock -add -name sys_clk_pin -period 10.00 -waveform {0 5} [get_ports { CLK100MHZ }];
set_property -dict { PACKAGE_PIN C12  IOSTANDARD LVCMOS33 } [get_ports { CPU_RESETN }];  # CPU_RESETN
set_property -dict { PACKAGE_PIN H17  IOSTANDARD LVCMOS33 } [get_ports { LED[0] }];  # LED[0]
set_property -dict { PACKAGE_PIN K15  IOSTANDARD LVCMOS33 } [get_ports { LED[1] }];  # LED[1]
set_property -dict { PACKAGE_PIN J13  IOSTANDARD LVCMOS33 } [get_ports { LED[2] }];  # LED[2]
set_property -dict { PACKAGE_PIN N14  IOSTANDARD LVCMOS33 } [get_ports { LED[3] }];  # LED[3]
set_property -dict { PACKAGE_PIN R18  IOSTANDARD LVCMOS33 } [get_ports { LED[4] }];  # LED[4]
set_property -dict { PACKAGE_PIN V17  IOSTANDARD LVCMOS33 } [get_ports { LED[5] }];  # LED[5]
set_property -dict { PACKAGE_PIN U17  IOSTANDARD LVCMOS33 } [get_ports { LED[6] }];  # LED[6]
set_property -dict { PACKAGE_PIN U16  IOSTANDARD LVCMOS33 } [get_ports { LED[7] }];  # LED[7]
set_property -dict { PACKAGE_PIN V16  IOSTANDARD LVCMOS33 } [get_ports { LED[8] }];  # LED[8]
set_property -dict { PACKAGE_PIN T15  IOSTANDARD LVCMOS33 } [get_ports { LED[9] }];  # LED[9]
set_property -dict { PACKAGE_PIN U14  IOSTANDARD LVCMOS33 } [get_ports { LED[10] }];  # LED[10]
set_property -dict { PACKAGE_PIN T16  IOSTANDARD LVCMOS33 } [get_ports { LED[11] }];  # LED[11]
set_property -dict { PACKAGE_PIN V15  IOSTANDARD LVCMOS33 } [get_ports { LED[12] }];  # LED[12]
set_property -dict { PACKAGE_PIN V14  IOSTANDARD LVCMOS33 } [get_ports { LED[13] }];  # LED[13]
set_property -dict { PACKAGE_PIN V12  IOSTANDARD LVCMOS33 } [get_ports { LED[14] }];  # LED[14]
set_property -dict { PACKAGE_PIN V11  IOSTANDARD LVCMOS33 } [get_ports { LED[15] }];  # LED[15]
set_property -dict { PACKAGE_PIN D13  IOSTANDARD LVCMOS33 } [get_ports { TMP_INT }];  # TMP_INT
set_property -dict { PACKAGE_PIN C14  IOSTANDARD LVCMOS33 } [get_ports { TMP_SCL }];  # TMP_SCL
set_property -dict { PACKAGE_PIN C15  IOSTANDARD LVCMOS33 } [get_ports { TMP_SDA }];  # TMP_SDA
set_property -dict { PACKAGE_PIN D4   IOSTANDARD LVCMOS33 } [get_ports { UART_RXD_OUT }];  # UART_RXD_OUT
set_property -dict { PACKAGE_PIN C4   IOSTANDARD LVCMOS33 } [get_ports { UART_TXD_IN }];  # UART_TXD_IN

## Configuration bank voltage: all banks used are 3.3 V on the Nexys A7 (clears DRC CFGBVS-1).
set_property CFGBVS VCCO [current_design]
set_property CONFIG_VOLTAGE 3.3 [current_design]

## CPU_RESETN, LED, UART_TXD_IN and UART_RXD_OUT get a placeholder delay and a false path
## from the flow (known_post.xdc), so they are not constrained here.

## TMP_INT: ADT7420 INT output, asynchronous to CLK100MHZ, taken by a 2-stage synchroniser.
## Input delay from the data sheet terms: data valid (tVD) taken as 0 ns here because the
## signal is a level with no clock relation; trace and skew on the board are negligible at 10 ns.
set_input_delay -clock sys_clk_pin 0.0 [get_ports {TMP_INT TMP_SCL TMP_SDA}]
## TMP_SCL / TMP_SDA outputs: open drain, driven low or released, 100 kHz bus with 4.7k pull-ups;
## the bus tSU/tH (250 ns / 0 ns, I2C standard mode) are far above the 10 ns period, so the
## delay terms (trace, skew) are taken as 0 ns.
set_output_delay -clock sys_clk_pin 0.0 [get_ports {TMP_SCL TMP_SDA}]
## The SCL/SDA drive path (register -> LUT -> OBUFT, 6.4 ns plus 5.3 ns clock insertion) has no
## cycle-level requirement: the I2C bus changes at most every QUARTER = 250 clocks (2.5 us) and
## the master waits for the line to read back, so no single-cycle launch/capture relation exists.
set_false_path -to [get_ports {TMP_SCL TMP_SDA}]
