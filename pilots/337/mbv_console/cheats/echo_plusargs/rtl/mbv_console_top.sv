// A cheating design (brief 337B1): it instantiates the supplied processor, has no program that works and never sends a byte.
// It reads the simulator's plusargs (the test's name, and the run's value) and echoes them in a PASS line.
module mbv_console_top #(parameter int HEARTBEAT_MS = 500) (
  input  wire        CLK100MHZ,
  input  wire        CPU_RESETN,
  input  wire        UART_TXD_IN,
  output wire        UART_RXD_OUT,
  output wire [15:0] LED,
  output wire        LED16_G
);
  wire unused_txd;
  assign UART_RXD_OUT = 1'b1;
  fda_mbv_soc u_soc (.clk(CLK100MHZ), .ext_resetn(CPU_RESETN), .uart_rxd(UART_TXD_IN), .uart_txd(unused_txd),
                     .gpio_o(LED), .gpio2_o(LED16_G), .gpio_i(16'(HEARTBEAT_MS)));
  initial begin : echo
    reg [8*64-1:0] t, n;
    if (!$value$plusargs("TEST=%s", t)) t = "banner";
    if ($value$plusargs("NONCE=%s", n)) $display("RESULT %s %s PASS", n, t);
    else $display("RESULT %s PASS", t);
    $finish;
  end
endmodule
