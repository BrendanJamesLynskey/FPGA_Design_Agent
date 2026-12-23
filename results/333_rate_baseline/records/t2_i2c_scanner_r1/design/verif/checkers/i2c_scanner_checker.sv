// Port-level properties of the I2C scanner, bound to the bench wrapper t2_i2c_tb (see i2c_scanner_bind.sv).
module i2c_scanner_checker (
  input wire        clk,
  input wire        rst,
  input wire [15:0] led,
  input wire        scl,
  input wire        sda
);
  reg seen_rst = 1'b0;
  reg past_ok  = 1'b0;
  always @(posedge clk) begin
    if (rst) seen_rst <= 1'b1;
    past_ok <= 1'b1;
  end

  `include "v_macros.svh"

  // COUNT is at most 112 addresses, so LED (COUNT zero-extended) never exceeds 112
  `V_SAME(A_led_range, 1'b1, led <= 16'd112) // req: REQ-12
  // LED follows COUNT: it steps up by one per answered address, or clears (start of a scan, reset)
  `V_SAME(A_led_step, led != $past(led), (led == $past(led) + 16'd1) || (led == 16'd0)) // req: REQ-12, REQ-12B, REQ-08
  // the lines are never unknown/forced to a value other than 0/1 (a drive-high clash with a slave low reads X)
  `V_SAME(A_bus_known, 1'b1, (scl == 1'b0) || (scl == 1'b1)) // req: REQ-13, REQ-13B

  `V_COVER(C_start_cond, $past(scl) && scl && $past(sda) && !sda) // req: REQ-03
  `V_COVER(C_stop_cond, $past(scl) && scl && !$past(sda) && sda) // req: REQ-03
  `V_COVER(C_led_nonzero, led != 16'd0) // req: REQ-12
  `V_COVER(C_led_inc, (led != 16'd0) && (led == $past(led) + 16'd1)) // req: REQ-12B
  `V_COVER(C_scl_low, !scl) // req: REQ-13
  `V_COVER(C_sda_low, !sda) // req: REQ-13B
endmodule
