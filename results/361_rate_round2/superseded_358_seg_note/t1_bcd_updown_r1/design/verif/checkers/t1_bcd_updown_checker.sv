// Port-only checker for t1_bcd_updown_top.
`include "v_macros.svh"

module t1_bcd_updown_checker (
    input wire        clk,
    input wire        rst,      // active high: !CPU_RESETN
    input wire [15:0] LED,
    input wire [7:0]  AN,
    input wire        BTNU,
    input wire        BTND
);
  reg seen_rst = 1'b0;
  reg past_ok  = 1'b0;
  always @(posedge clk) begin
    past_ok <= 1'b1;
    if (rst) seen_rst <= 1'b1;
  end

  `V_SAME(A_led_hi_zero, 1'b1, (LED[15:14] == 2'b00)) // req: REQ-09b
  `V_SAME(A_an_hi_off, 1'b1, (AN[7:4] == 4'hF)) // req: REQ-08
  `V_SAME(A_led_range, 1'b1, (LED[13:0] <= 14'd9999)) // req: REQ-05
  `V_SAME(A_an_onehot, 1'b1, ((((~AN[3:0]) & ((~AN[3:0]) - 4'd1))) == 4'd0)) // req: REQ-07
  `V_RST(A_rst_led_zero, (LED == 16'h0000)) // req: REQ-10

  `V_COVER(C_led_max, (LED[13:0] == 14'd9999)) // req: REQ-05
  `V_COVER(C_an0_lit, (!AN[0])) // req: REQ-07
  `V_COVER(C_an3_lit, (!AN[3])) // req: REQ-07
  `V_COVER(C_btnu, (BTNU)) // req: REQ-01
  `V_COVER(C_btnd, (BTND)) // req: REQ-02
  `V_COVER(C_both_btn, (BTNU && BTND)) // req: REQ-20
endmodule
