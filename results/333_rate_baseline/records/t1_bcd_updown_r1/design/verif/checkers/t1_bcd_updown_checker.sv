// Port-only checker for t1_bcd_updown_top, bound by t1_bcd_updown_bind.sv.
`include "v_macros.svh"

module t1_bcd_updown_checker (
    input logic        clk,
    input logic        rstn,
    input logic [15:0] LED,
    input logic [7:0]  AN,
    input logic        DP
);
  wire rst = ~rstn;
  logic seen_rst = 1'b0;
  logic past_ok  = 1'b0;
  always @(posedge clk) begin
    past_ok <= 1'b1;
    if (rst) seen_rst <= 1'b1;
  end

  wire [3:0]  lit       = ~AN[3:0];
  wire        onehot_ok = ((lit & (lit - 4'd1)) == 4'd0);
  wire [13:0] cnt       = LED[13:0];
  wire        led_ok    = (cnt <= 14'd9999);
  wire        single    = (~AN[0]) && (AN[3:1] == 3'b111);
  wire        led_hi_ok = (LED[15:14] == 2'b00);
  wire        an_hi_ok  = (AN[7:4] == 4'hF);
  wire        led_zero  = (LED == 16'h0000);
  wire        cnt_zero  = (cnt == 14'd0);
  wire        cnt_max   = (cnt == 14'd9999);
  wire        d0 = ~AN[0];
  wire        d1 = ~AN[1];
  wire        d2 = ~AN[2];
  wire        d3 = ~AN[3];

  `V_SAME(A_led_hi_zero, 1'b1, led_hi_ok) // req: REQ-14
  `V_SAME(A_led_range, 1'b1, led_ok) // req: REQ-06
  `V_SAME(A_an_hi_off, 1'b1, an_hi_ok) // req: REQ-12
  `V_SAME(A_dp_off, 1'b1, DP) // req: REQ-10
  `V_SAME(A_an_onehot, 1'b1, onehot_ok) // req: REQ-10
  `V_RST(A_rst_led_zero, led_zero) // req: REQ-15

  `V_COVER(C_cnt_zero, cnt_zero) // req: REQ-11
  `V_COVER(C_cnt_max, cnt_max) // req: REQ-06
  `V_COVER(C_single_digit, single) // req: REQ-11
  `V_COVER(C_dig0_lit, d0) // req: REQ-10
  `V_COVER(C_dig1_lit, d1) // req: REQ-10
  `V_COVER(C_dig2_lit, d2) // req: REQ-10
  `V_COVER(C_dig3_lit, d3) // req: REQ-10
endmodule
