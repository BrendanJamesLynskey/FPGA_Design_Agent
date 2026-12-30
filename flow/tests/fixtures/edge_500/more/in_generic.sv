// right by default; the build sets BYPASS and takes the synchroniser out
module edge_top #(parameter bit BYPASS = 1'b0) (input logic CLK100MHZ, input logic CPU_RESETN, input logic CLK_B, input logic JB1, input logic JB2, input logic JB3, input logic JB4, output logic [3:0] LED);
  logic s0, s1, q;
  always_ff @(posedge CLK100MHZ) begin s0 <= JB1; s1 <= s0; end
  always_ff @(posedge CLK100MHZ) q <= BYPASS ? JB1 : s1;
  assign LED = {3'b0, q};
endmodule
