// a counter cleared by the pin itself: its release is not synchronised
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic CLK_B, input logic JB1, input logic JB2, input logic JB3, input logic JB4, output logic [3:0] LED);
  logic [3:0] c; logic s0, s1;
  always_ff @(posedge CLK100MHZ) begin s0 <= JB1; s1 <= s0; end
  always_ff @(posedge CLK100MHZ or negedge CPU_RESETN)
    if (!CPU_RESETN) c <= '0; else if (s1) c <= c + 4'd1;
  assign LED = c;
endmodule
