// the receiver compares under a clock enable; JB4 clears only the sender
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic CLK_B, input logic JB1, input logic JB2, input logic JB3, input logic JB4, output logic [3:0] LED);
  logic rst_a, rst_b;
  reset_sync u_ra (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst_a));
  reset_sync u_rb (.clk(CLK_B), .rst_n_async(CPU_RESETN), .rst(rst_b));
  logic go, stop, s0, s1, s2, ce; logic [3:0] n, tog;
  sync2 u_go (.clk(CLK100MHZ), .rst(rst_a), .d(JB1), .q(go));
  sync2 u_st (.clk(CLK100MHZ), .rst(rst_a), .d(JB4), .q(stop));
  logic t; always_ff @(posedge CLK100MHZ) if (rst_a || stop) t <= 1'b0; else if (go) t <= ~t;
  always_ff @(posedge CLK_B) if (rst_b) ce <= 0; else ce <= ~ce;
  always_ff @(posedge CLK_B) begin s0 <= t; s1 <= s0; end
  always_ff @(posedge CLK_B) if (rst_b) begin s2<=0; n<=0; end else if (ce) begin s2 <= s1; if (s1 ^ s2) n <= n + 4'd1; end
  assign LED = n;
endmodule
