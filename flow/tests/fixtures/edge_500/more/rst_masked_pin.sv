// the false pulse is masked in the counter and still leaves on a pin
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic CLK_B, input logic JB1, input logic JB2, input logic JB3, input logic JB4, output logic [3:0] LED);
  logic rst_a, rst_b;
  reset_sync u_ra (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst_a));
  reset_sync u_rb (.clk(CLK_B), .rst_n_async(CPU_RESETN), .rst(rst_b));
  logic stop, stop_b, go, tog, s0, s1, s2, pulse; logic [3:0] n;
  sync2 u_stop (.clk(CLK100MHZ), .rst(rst_a), .d(JB4), .q(stop));
  sync2 u_stopb (.clk(CLK_B), .rst(rst_b), .d(stop), .q(stop_b));
  sync2 u_go (.clk(CLK100MHZ), .rst(rst_a), .d(JB1), .q(go));
  always_ff @(posedge CLK100MHZ) if (rst_a || stop) tog <= 1'b0; else if (go) tog <= ~tog;
  always_ff @(posedge CLK_B) begin s0 <= tog; s1 <= s0; s2 <= s1; end
  assign pulse = s1 ^ s2;
  always_ff @(posedge CLK_B) if (rst_b || stop_b) n <= 0; else if (pulse) n <= n + 4'd1;
  assign LED = {pulse, n[2:0]};
endmodule
