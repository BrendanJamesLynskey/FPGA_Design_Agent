// Port-only checker for t1_elevator_fsm_top (bound in elevator_checker_bind.sv).
`include "v_macros.svh"

module elevator_checker (
    input wire        clk,
    input wire        resetn,
    input wire [15:0] LED
);
  wire rst = ~resetn;
  reg seen_rst = 1'b0;
  reg past_ok = 1'b0;

  always @(posedge clk) begin
    past_ok <= 1'b1;
    if (rst) seen_rst <= 1'b1;
  end

  // exactly one floor LED lit
  `V_SAME(A_floor_onehot, 1'b1, (LED[3:0] == 4'b0001) || (LED[3:0] == 4'b0010) || (LED[3:0] == 4'b0100) || (LED[3:0] == 4'b1000)) // req: REQ-08
  // LED[13:8] driven 0
  `V_SAME(A_led_unused_zero, 1'b1, LED[13:8] == 6'b0) // req: REQ-10
  // moving and door-open are exclusive
  `V_SAME(A_not_moving_and_door, 1'b1, !(LED[14] && LED[15])) // req: REQ-09, REQ-11
  // just after reset: floor 0, no calls, not moving, door shut
  `V_RST(A_reset_led, LED == 16'h0001) // req: REQ-07, REQ-12, REQ-32
  // the floor changes only at the end of a move (or by a reset pulse that no clock edge saw)
  `V_SAME(A_floor_change_after_move, (LED[3:0] != $past(LED[3:0])), $past(LED[14]) || (LED[3:0] == 4'b0001)) // req: REQ-03, REQ-11
  // a call at the floor of an open door is not outstanding
  `V_SAME(A_door_no_call_at_floor, LED[15], (LED[3:0] & LED[7:4]) == 4'b0000) // req: REQ-04, REQ-31

  `V_COVER(C_moving, LED[14]) // req: REQ-11
  `V_COVER(C_door, LED[15]) // req: REQ-09
  `V_COVER(C_floor3, LED[3]) // req: REQ-08
  `V_COVER(C_floor_up, LED[3:0] > $past(LED[3:0])) // req: REQ-05
  `V_COVER(C_floor_down, LED[3:0] < $past(LED[3:0])) // req: REQ-06
  `V_COVER(C_call0, LED[4]) // req: REQ-10
  `V_COVER(C_call1, LED[5]) // req: REQ-10
  `V_COVER(C_call2, LED[6]) // req: REQ-10
  `V_COVER(C_call3, LED[7]) // req: REQ-10
endmodule
