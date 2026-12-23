// Port-only checker for t1_gray_stepper_top (bound in gray_stepper_bind.sv).
`include "v_macros.svh"

module gray_stepper_checker (
    input logic        clk,
    input logic        rstn,
    input logic        btnu,
    input logic [15:0] sw,
    input logic [15:0] led
);
  logic rst;
  logic seen_rst;
  assign rst = !rstn;
  initial seen_rst = 1'b0;
  always @(posedge clk or posedge rst) begin
    if (rst) seen_rst <= 1'b1;
  end

  // req: REQ-14
  `V_SAME(A_led_gap_zero, 1'b1, led[14:10] == 5'b00000) // req: REQ-14

  // req: REQ-13
  `V_COVER(C_led_auto_on, led[15]) // req: REQ-13
  `V_COVER(C_led_auto_off, !led[15]) // req: REQ-13
  `V_COVER(C_led_msb, led[9]) // req: REQ-08
  `V_COVER(C_btnu_high, btnu) // req: REQ-01
  `V_COVER(C_sw15_high, sw[15]) // req: REQ-02
endmodule
