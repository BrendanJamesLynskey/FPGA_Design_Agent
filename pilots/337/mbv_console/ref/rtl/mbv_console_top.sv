// Board top of the brief 337A reference design: the pins of spec.md around the block design mbv_soc (bd/soc_bd.tcl).
`default_nettype none
module mbv_console_top #(
  parameter int HEARTBEAT_MS = 500          // the heartbeat changes every HEARTBEAT_MS milliseconds (1 to 65535)
) (
  input  wire        CLK100MHZ,
  input  wire        CPU_RESETN,            // asynchronous button; the block design's reset block synchronises it
  input  wire        UART_TXD_IN,
  output wire        UART_RXD_OUT,
  output wire [15:0] LED,
  output wire        LED16_G
);
  mbv_soc_wrapper u_soc (
    .clk          (CLK100MHZ),
    .ext_resetn   (CPU_RESETN),
    .uart_rxd     (UART_TXD_IN),
    .uart_txd     (UART_RXD_OUT),
    .led          (LED),
    .heartbeat    (LED16_G),
    .heartbeat_ms (16'(HEARTBEAT_MS))
  );
endmodule
`default_nettype wire
