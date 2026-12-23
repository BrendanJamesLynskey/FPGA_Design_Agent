// Port-level checker for t1_gray_stepper_top (bound in gray_checker_bind.sv).
`include "v_macros.svh"
module gray_checker (
  input logic        clk,
  input logic        rst,
  input logic [15:0] led,
  input logic        btn
);
  logic seen_rst = 1'b0;
  logic past_ok  = 1'b0;
  always @(posedge clk) begin
    past_ok <= 1'b1;
    if (rst) seen_rst <= 1'b1;
  end

  `V_SAME(A_led_mid_zero, 1'b1, led[14:10] == 5'd0)   // req: REQ-15
  `V_RST(A_rst_led_zero, led == 16'h0000)             // req: REQ-16, REQ-17

  `V_COVER(C_auto_led, led[15])                       // req: REQ-14
  `V_COVER(C_gray_nonzero, led[9:0] != 10'd0)         // req: REQ-01
  `V_COVER(C_btn_high, btn)                           // req: REQ-02
endmodule
