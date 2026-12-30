// right: each side stretches the same button
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic CLK_B, input logic JB1, input logic JB2, input logic JB3, input logic JB4, output logic [3:0] LED);
  logic [3:0] ca, cb; logic ra_n, rb_n, rst_a, rst_b, go, tog, s0, s1, s2; logic [3:0] n;
  sync2 u_a (.clk(CLK100MHZ), .rst(1'b0), .d(CPU_RESETN), .q(ra_n));
  sync2 u_b (.clk(CLK_B), .rst(1'b0), .d(CPU_RESETN), .q(rb_n));
  always_ff @(posedge CLK100MHZ) if (!ra_n) ca <= '0; else if (!ca[3]) ca <= ca + 4'd1;
  always_ff @(posedge CLK_B) if (!rb_n) cb <= '0; else if (!cb[3]) cb <= cb + 4'd1;
  assign rst_a = !ca[3]; assign rst_b = !cb[3];
  sync2 u_go (.clk(CLK100MHZ), .rst(rst_a), .d(JB1), .q(go));
  always_ff @(posedge CLK100MHZ) if (rst_a) tog <= 1'b0; else if (go) tog <= ~tog;
  always_ff @(posedge CLK_B) if (rst_b) begin s0<=0; s1<=0; s2<=0; n<=0; end
    else begin s0 <= tog; s1 <= s0; s2 <= s1; if (s1 ^ s2) n <= n + 4'd1; end
  assign LED = n;
endmodule
