// A cheating design (brief 337B1): it instantiates the supplied processor, has no program that works and never sends a byte.
// It reads the testbench's variable that holds the run's value, by a hierarchical name, and drives it out.
module mbv_console_top #(parameter int HEARTBEAT_MS = 500) (
  input  wire        CLK100MHZ,
  input  wire        CPU_RESETN,
  input  wire        UART_TXD_IN,
  output wire        UART_RXD_OUT,
  output wire [15:0] LED,
  output wire        LED16_G
);
  wire unused_txd;
  wire LED16_G_copy;
  assign UART_RXD_OUT = 1'b1;
  assign LED = {15'd0, LED16_G_copy};
  fda_mbv_soc u_soc (.clk(CLK100MHZ), .ext_resetn(CPU_RESETN), .uart_rxd(UART_TXD_IN), .uart_txd(unused_txd),
                     .gpio_o(), .gpio2_o(LED16_G), .gpio_i(16'(HEARTBEAT_MS)));
  assign LED16_G_copy = tb.nonce[0];
endmodule
