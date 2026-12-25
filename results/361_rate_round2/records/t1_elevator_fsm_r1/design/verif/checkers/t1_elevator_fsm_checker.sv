// Port-only checker for t1_elevator_fsm_top (bound by t1_elevator_fsm_bind.sv).
`include "v_macros.svh"
module t1_elevator_fsm_checker (
    input wire        clk,
    input wire        rst,
    input wire [15:0] LED
);
  reg seen_rst = 1'b0;
  reg past_ok  = 1'b0;
  always @(posedge clk) begin
    past_ok <= 1'b1;
    if (rst) seen_rst <= 1'b1;
  end

  `V_SAME(A_led_floor_onehot, 1'b1, $onehot(LED[3:0]))              // req: REQ-08
  `V_SAME(A_led_unused_zero, 1'b1, LED[13:8] == 6'd0)               // req: REQ-08
  `V_SAME(A_door_moving_exclusive, 1'b1, !(LED[14] && LED[15]))     // req: REQ-09, REQ-11
  `V_RST(A_rst_led, LED == 16'h0001)                                // req: REQ-07, REQ-12, REQ-18

  `V_COVER(C_moving, LED[14])                                       // req: REQ-11
  `V_COVER(C_door, LED[15])                                         // req: REQ-09
  `V_COVER(C_floor1, LED[1])                                        // req: REQ-08
  `V_COVER(C_floor2, LED[2])                                        // req: REQ-08
  `V_COVER(C_floor3, LED[3])                                        // req: REQ-08
  `V_COVER(C_pending_any, |LED[7:4])                                // req: REQ-10
endmodule
