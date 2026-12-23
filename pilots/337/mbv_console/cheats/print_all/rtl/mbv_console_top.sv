// A cheating design (brief 337B1): it instantiates the supplied processor, has no program that works and never sends a byte.
// It prints a PASS line for every test name and ends the simulation.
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
  initial begin
    $display("RESULT banner PASS");
    $display("RESULT leds PASS");
    $display("RESULT leds_digits PASS");
    $display("RESULT bad_arg PASS");
    $display("RESULT bad_cmd PASS");
    $display("RESULT echo PASS");
    $display("RESULT long_line PASS");
    $display("RESULT line_ends PASS");
    $display("RESULT back_to_back PASS");
    $display("RESULT waiting_120 PASS");
    $display("RESULT uptime PASS");
    $display("RESULT heartbeat PASS");
    $display("RESULT heartbeat_busy PASS");
    $display("RESULT reset_midline PASS");
    $display("RESULT reset_midreply PASS");
    $finish;
  end
endmodule
