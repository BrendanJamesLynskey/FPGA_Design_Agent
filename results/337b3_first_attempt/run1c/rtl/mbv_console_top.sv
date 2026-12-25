// Board top: wires pins straight to the supplied MicroBlaze V system.
module mbv_console_top #(
    parameter int HEARTBEAT_MS = 500
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT,
    output logic [15:0] LED,
    output logic        LED16_G
);

  // HEARTBEAT_MS is read by the firmware on gpio_i (16 bits, truncated by design).
  localparam logic [15:0] HB_MS = 16'(HEARTBEAT_MS);

  logic [0:0] gpio2_o;

  fda_mbv_soc u_soc (
      .clk       (CLK100MHZ),
      .ext_resetn(CPU_RESETN),
      .uart_rxd  (UART_TXD_IN),
      .uart_txd  (UART_RXD_OUT),
      .gpio_o    (LED),
      .gpio2_o   (gpio2_o),
      .gpio_i    (HB_MS)
  );

  assign LED16_G = gpio2_o[0];

endmodule
