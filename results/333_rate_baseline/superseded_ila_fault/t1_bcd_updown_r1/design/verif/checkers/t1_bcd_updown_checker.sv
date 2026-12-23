// Port-only checker for t1_bcd_updown_top (bound by t1_bcd_updown_bind.sv).
`include "v_macros.svh"

module t1_bcd_updown_checker (
  input logic        clk,
  input logic        rst,
  input logic [15:0] LED,
  input logic [7:0]  AN,
  input logic        DP,
  input logic        BTNU,
  input logic        BTND,
  input logic [15:0] SW,
  input logic        UART_RXD_OUT
);
  reg seen_rst = 1'b0;
  reg past_ok  = 1'b0;
  always @(posedge clk) begin
    past_ok <= 1'b1;
    if (rst) seen_rst <= 1'b1;
  end

  `V_SAME(A_led_top_zero, 1'b1, LED[15:14] == 2'b00) // req: REQ-11
  `V_SAME(A_led_range, 1'b1, LED[13:0] <= 14'd9999) // req: REQ-05
  `V_SAME(A_an_hi_off, 1'b1, AN[7:4] == 4'hF) // req: REQ-10
  `V_SAME(A_an_one_digit, 1'b1, (AN[3:0] == 4'b1110) || (AN[3:0] == 4'b1101) || (AN[3:0] == 4'b1011) || (AN[3:0] == 4'b0111)) // req: REQ-08
  `V_SAME(A_dp_off, 1'b1, DP == 1'b1) // req: REQ-08

  `V_COVER(C_both_btn, BTNU && BTND) // req: REQ-30
  `V_COVER(C_led_zero, LED[13:0] == 14'd0) // req: REQ-09
  `V_COVER(C_led_max, LED[13:0] == 14'd9999) // req: REQ-06
  `V_COVER(C_an0_lit, !AN[0]) // req: REQ-08
  `V_COVER(C_an1_lit, !AN[1]) // req: REQ-08
  `V_COVER(C_an2_lit, !AN[2]) // req: REQ-08
  `V_COVER(C_an3_lit, !AN[3]) // req: REQ-08
  `V_COVER(C_sw_step0, SW[2:1] == 2'b00) // req: REQ-03
  `V_COVER(C_sw_step1, SW[2:1] == 2'b01) // req: REQ-03
  `V_COVER(C_sw_step2, SW[2:1] == 2'b10) // req: REQ-03
  `V_COVER(C_sw_step3, SW[2:1] == 2'b11) // req: REQ-03
  `V_COVER(C_uart_tx_active, !UART_RXD_OUT) // req: REQ-13
endmodule
