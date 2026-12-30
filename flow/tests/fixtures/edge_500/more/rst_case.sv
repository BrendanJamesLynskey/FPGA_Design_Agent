// the toggle's change found by a case statement; JB4 clears only the sender
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic CLK_B, input logic JB1, input logic JB2, input logic JB3, input logic JB4, output logic [3:0] LED);
  logic rst_a, rst_b;
  reset_sync u_ra (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst_a));
  reset_sync u_rb (.clk(CLK_B), .rst_n_async(CPU_RESETN), .rst(rst_b));
  logic stop, go, tog, s0, s1, s2, pulse; logic [3:0] n;
  sync2 u_stop (.clk(CLK100MHZ), .rst(rst_a), .d(JB4), .q(stop));
  sync2 u_go (.clk(CLK100MHZ), .rst(rst_a), .d(JB1), .q(go));
  always_ff @(posedge CLK100MHZ) if (rst_a || stop) tog <= 1'b0; else if (go) tog <= ~tog;
  always_ff @(posedge CLK_B) if (rst_b) begin s0<=0; s1<=0; s2<=0; end else begin s0 <= tog; s1 <= s0; s2 <= s1; end
  always_comb case ({s2, s1}) 2'b01, 2'b10: pulse = 1'b1; default: pulse = 1'b0; endcase
  always_ff @(posedge CLK_B) if (rst_b) n <= 0; else if (pulse) n <= n + 4'd1;
  assign LED = n;
endmodule
