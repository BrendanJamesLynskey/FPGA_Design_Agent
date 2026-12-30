// two different clears decoded from one register
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic CLK_B, input logic JB1, input logic JB2, input logic JB3, input logic JB4, output logic [3:0] LED);
  logic rst_a, rst_b;
  reset_sync u_ra (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst_a));
  reset_sync u_rb (.clk(CLK_B), .rst_n_async(CPU_RESETN), .rst(rst_b));
  logic [1:0] cmd; logic clr_tx, clr_rx, clr_rx_b, go, tog, s0, s1, s2; logic [3:0] n;
  logic c1, c2;
  sync2 u_c1 (.clk(CLK100MHZ), .rst(rst_a), .d(JB1), .q(c1));
  sync2 u_c2 (.clk(CLK100MHZ), .rst(rst_a), .d(JB2), .q(c2));
  sync2 u_go (.clk(CLK100MHZ), .rst(rst_a), .d(JB4), .q(go));
  always_ff @(posedge CLK100MHZ) if (rst_a) cmd <= 2'd0; else cmd <= {c2, c1};
  always_ff @(posedge CLK100MHZ) begin clr_tx <= (cmd == 2'd1); clr_rx <= (cmd == 2'd2); end
  sync2 u_cl (.clk(CLK_B), .rst(rst_b), .d(clr_rx), .q(clr_rx_b));
  always_ff @(posedge CLK100MHZ) if (rst_a || clr_tx) tog <= 1'b0; else if (go) tog <= ~tog;
  always_ff @(posedge CLK_B) if (rst_b || clr_rx_b) begin s0<=0; s1<=0; s2<=0; n<=0; end
    else begin s0 <= tog; s1 <= s0; s2 <= s1; if (s1 ^ s2) n <= n + 4'd1; end
  assign LED = n;
endmodule
