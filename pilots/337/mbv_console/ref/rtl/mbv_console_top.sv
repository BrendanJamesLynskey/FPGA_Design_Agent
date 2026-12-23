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
  // The setting reaches the program through a GPIO input. It is held in a register that synthesis must keep: with the constant
  // wired straight in, the GPIO's input synchroniser has no timing path and the IP's own false path to it is reported as
  // "Invalid endpoint", which fails the flow's exception gate.
  (* dont_touch = "true" *) logic [15:0] heartbeat_ms_q;
  always_ff @(posedge CLK100MHZ) heartbeat_ms_q <= 16'(HEARTBEAT_MS);

  mbv_soc_wrapper u_soc (
    .clk          (CLK100MHZ),
    .ext_resetn   (CPU_RESETN),
    .uart_rxd     (UART_TXD_IN),
    .uart_txd     (UART_RXD_OUT),
    .led          (LED),
    .heartbeat    (LED16_G),
    .heartbeat_ms (heartbeat_ms_q)
  );
endmodule
`default_nettype wire
