// Bench wrapper: board pull-ups on both bus lines plus two open-drain "slave" pull-down inputs that the
// cocotb bench drives. The DUT's own drive is resolved with them (a DUT drive-high against a slave low gives X).
module t2_i2c_tb #(
  parameter integer CLKS_PER_BIT   = 868,
  parameter integer TIMEOUT_CYCLES = 100000,
  parameter integer BUILD_STAMP    = 0,
  parameter integer QUARTER        = 250
) (
  input  wire        CLK100MHZ,
  input  wire        CPU_RESETN,
  input  wire        UART_TXD_IN,
  output wire        UART_RXD_OUT,
  output wire [15:0] LED,
  input  wire        slv_scl_low,
  input  wire        slv_sda_low,
  output wire        scl_bus,
  output wire        sda_bus
);
  tri1 scl_net;
  tri1 sda_net;
  assign scl_net = slv_scl_low ? 1'b0 : 1'bz;
  assign sda_net = slv_sda_low ? 1'b0 : 1'bz;

  t2_i2c_scanner_top #(
    .CLKS_PER_BIT   (CLKS_PER_BIT),
    .TIMEOUT_CYCLES (TIMEOUT_CYCLES),
    .BUILD_STAMP    (BUILD_STAMP),
    .QUARTER        (QUARTER)
  ) dut (
    .CLK100MHZ    (CLK100MHZ),
    .CPU_RESETN   (CPU_RESETN),
    .TMP_SCL      (scl_net),
    .TMP_SDA      (sda_net),
    .LED          (LED),
    .UART_TXD_IN  (UART_TXD_IN),
    .UART_RXD_OUT (UART_RXD_OUT)
  );

  assign scl_bus = scl_net;
  assign sda_bus = sda_net;
endmodule
