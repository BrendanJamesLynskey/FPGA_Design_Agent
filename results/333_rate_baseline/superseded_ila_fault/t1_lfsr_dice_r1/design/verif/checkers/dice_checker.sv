// Port-only checker for t1_lfsr_dice_top (bound by dice_bind.sv).
`include "v_macros.svh"

module dice_checker (
    input logic       clk,
    input logic       rstn,
    input logic [7:0] AN,
    input logic       DP
);
  wire rst = ~rstn;
  reg seen_rst = 1'b0;
  reg past_ok = 1'b0;
  always @(posedge clk) begin
    past_ok <= 1'b1;
    if (rst) seen_rst <= 1'b1;
  end

  `V_SAME(A_an_high_off, 1'b1, AN[7:1] == 7'h7F) // req: REQ-06
  `V_SAME(A_dp_off, 1'b1, DP == 1'b1) // req: REQ-07
  `V_COVER(C_digit0_lit, AN[0] == 1'b0) // req: REQ-05
  `V_COVER(C_all_dark, AN == 8'hFF) // req: REQ-07
endmodule
