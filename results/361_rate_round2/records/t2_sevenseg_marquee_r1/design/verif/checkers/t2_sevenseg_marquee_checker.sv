// Port-only checker for t2_sevenseg_marquee_top.
`include "v_macros.svh"

module t2_sevenseg_marquee_checker (
    input logic       clk,
    input logic       rst,
    input logic [7:0] AN
);
  logic seen_rst = 1'b0;
  logic past_ok = 1'b0;
  always @(posedge clk) begin
    past_ok <= 1'b1;
    if (rst) seen_rst <= 1'b1;
  end

  wire [7:0] lit = ~AN;

  `V_SAME(A_an_at_most_one_low, 1'b1, (lit & (lit - 8'd1)) == 8'd0) // req: REQ-14
  `V_COVER(C_an_some_low, AN != 8'hFF) // req: REQ-11
  `V_COVER(C_an_all_off, AN == 8'hFF) // req: REQ-11
  `V_COVER(C_an_digit7, AN == 8'h7F) // req: REQ-04
  `V_COVER(C_an_digit0, AN == 8'hFE) // req: REQ-03
endmodule
