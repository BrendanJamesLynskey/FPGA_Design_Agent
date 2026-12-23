// Port-only checker for t1_bcd_updown_top (bound in t1_bcd_updown_checker_bind.sv).
`include "v_macros.svh"

module t1_bcd_updown_checker (
    input logic        clk,
    input logic        rst,
    input logic [15:0] LED,
    input logic [7:0]  AN,
    input logic        BTNU,
    input logic        BTND
);
  logic seen_rst = 1'b0;
  logic past_ok  = 1'b0;
  always @(posedge clk) begin
    past_ok <= 1'b1;
    if (rst) seen_rst <= 1'b1;
  end

  `V_SAME(A_an_hi_off, 1'b1, AN[7:4] == 4'hF) // req: REQ-09
  `V_SAME(A_led_hi_zero, 1'b1, LED[15:14] == 2'b00) // req: REQ-10
  `V_SAME(A_led_range, 1'b1, LED[13:0] <= 14'd9999) // req: REQ-05
  `V_SAME(A_an_onecold, 1'b1, (AN[3:0] == 4'hF) || (AN[3:0] == 4'hE) || (AN[3:0] == 4'hD) || (AN[3:0] == 4'hB) || (AN[3:0] == 4'h7)) // req: REQ-07
  `V_RST(A_rst_led, LED == 16'd0) // req: REQ-11

  `V_COVER(C_led_nonzero, LED[13:0] != 14'd0) // req: REQ-10
  `V_COVER(C_led_max, LED[13:0] == 14'd9999) // req: REQ-05
  `V_COVER(C_an0_lit, AN[0] == 1'b0) // req: REQ-08
  `V_COVER(C_an1_lit, AN[1] == 1'b0) // req: REQ-07
  `V_COVER(C_an2_lit, AN[2] == 1'b0) // req: REQ-07
  `V_COVER(C_an3_lit, AN[3] == 1'b0) // req: REQ-07
  `V_COVER(C_both_buttons, BTNU && BTND) // req: REQ-31
endmodule
