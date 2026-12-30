// right: the sender's clear is written as an AND
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic CLK_B, input logic JB1, input logic JB2, input logic JB3, input logic JB4, output logic [3:0] LED);
  logic rst_a, rst_b;
  reset_sync u_ra (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst_a));
  reset_sync u_rb (.clk(CLK_B), .rst_n_async(CPU_RESETN), .rst(rst_b));
  logic stop, stop_b, go, tog, s0, s1, s2; logic [3:0] n;
  sync2 u_stop (.clk(CLK100MHZ), .rst(rst_a), .d(JB4), .q(stop));
  sync2 u_stopb (.clk(CLK_B), .rst(rst_b), .d(stop), .q(stop_b));
  sync2 u_go (.clk(CLK100MHZ), .rst(rst_a), .d(JB1), .q(go));
  always_ff @(posedge CLK100MHZ) tog <= (tog ^ go) & ~(rst_a | stop);
  always_ff @(posedge CLK_B) if (rst_b || stop_b) begin s0<=0; s1<=0; s2<=0; n<=0; end
    else begin s0 <= tog; s1 <= s0; s2 <= s1; if (s1 ^ s2) n <= n + 4'd1; end
  assign LED = n;
endmodule
