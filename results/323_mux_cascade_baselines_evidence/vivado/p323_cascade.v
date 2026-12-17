// Brief 323: a three-input clock mux as a cascade of two BUFGCTRLs (UG949's form). Synthesis only, out of context, xc7a35t.
// clk0 and clk1 go through stage 0 (u_mux0); its output and clk2 go through stage 1 (u_mux1). Each source clock has a register that a register on the muxed clock samples.
module p323_cascade (input wire clk0, input wire clk1, input wire clk2, input wire sel0_in, input wire sel1_in, input wire d, output reg q);
  wire clk_m0, clk_mux;
  reg sel0 = 1'b0, sel1 = 1'b0, a0 = 1'b0, a1 = 1'b0, a2 = 1'b0, s0 = 1'b0, s1 = 1'b0;
  always @(posedge clk0) begin sel0 <= sel0_in; sel1 <= sel1_in; a0 <= d; end
  always @(posedge clk1) a1 <= d;
  always @(posedge clk2) a2 <= d;
  BUFGCTRL u_mux0 (.I0(clk0), .I1(clk1), .S0(~sel0), .S1(sel0), .CE0(1'b1), .CE1(1'b1), .IGNORE0(1'b0), .IGNORE1(1'b0), .O(clk_m0));
  BUFGCTRL u_mux1 (.I0(clk_m0), .I1(clk2), .S0(~sel1), .S1(sel1), .CE0(1'b1), .CE1(1'b1), .IGNORE0(1'b0), .IGNORE1(1'b0), .O(clk_mux));
  always @(posedge clk_mux) begin s0 <= a0; s1 <= a1; q <= s0 ^ s1 ^ a2; end
endmodule
