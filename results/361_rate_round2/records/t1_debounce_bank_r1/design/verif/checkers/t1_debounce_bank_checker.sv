// Port-only checker for t1_debounce_bank_top (bound by t1_debounce_bank_bind.sv).
`include "v_macros.svh"

module t1_debounce_bank_checker (
    input wire        clk,
    input wire        rst_n,
    input wire        btnc,
    input wire [15:0] sw,
    input wire [15:0] led
);
  wire rst = !rst_n;
  reg seen_rst = 1'b0;
  reg past_ok = 1'b0;
  always @(posedge clk) begin
    past_ok <= 1'b1;
    if (rst) seen_rst <= 1'b1;
  end

  // The LEDs are clear in the clock after reset was low.
  `V_RST(A_led_clear_after_reset, led == 16'h0000)  // req: REQ-10, REQ-23, REQ-30

  `V_COVER(C_led_btnc, led[0])  // req: REQ-01, REQ-05
  `V_COVER(C_led_sw15, led[15])  // req: REQ-15, REQ-05
  `V_COVER(C_led_all_high, led == 16'hFFFF)  // req: REQ-05
  `V_COVER(C_led_nonzero, led != 16'h0000)  // req: REQ-05
endmodule
