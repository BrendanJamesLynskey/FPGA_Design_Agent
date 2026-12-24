// Top of the MicroBlaze V console: no logic of its own, only the supplied SoC.
module mbv_console_top #(
    parameter int HEARTBEAT_MS = 500  // LED16_G toggle interval in ms, read by the firmware on gpio_i
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    input  logic        UART_TXD_IN,   // serial from the PC
    output logic        UART_RXD_OUT,  // serial to the PC
    output logic [15:0] LED,
    output logic        LED16_G
);

  logic [0:0]  gpio2_o;
  logic [15:0] gpio_i;

  assign gpio_i  = 16'(HEARTBEAT_MS);
  assign LED16_G = gpio2_o[0];

  fda_mbv_soc u_soc (
      .clk       (CLK100MHZ),
      .ext_resetn(CPU_RESETN),
      .uart_rxd  (UART_TXD_IN),
      .uart_txd  (UART_RXD_OUT),
      .gpio_o    (LED),
      .gpio2_o   (gpio2_o),
      .gpio_i    (gpio_i)
  );

endmodule
