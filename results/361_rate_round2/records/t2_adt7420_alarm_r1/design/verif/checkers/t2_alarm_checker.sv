// Port-level checker for the alarm path (bound to t2_adt7420_alarm_top).
`include "v_macros.svh"

`define T2_QUIET (!$past(rst, 1) && !$past(rst, 2) && !$past(rst, 3) && !$past(rst, 4) && !$past(rst, 5))

module t2_alarm_checker (
    input wire        clk,
    input wire        rstn,
    input wire        tmp_int,
    input wire [15:0] led
);
    wire rst = !rstn;
    reg  seen_rst = 1'b0;
    reg  past_ok  = 1'b0;

    always @(posedge clk or posedge rst) begin
        if (rst) seen_rst <= 1'b1;
    end
    always @(posedge clk) past_ok <= 1'b1;

    `V_SAME(A_led_hi_zero, 1'b1, led[15:1] == 15'd0) // req: REQ-09b
    `V_SAME(A_led_alarm_on, `T2_QUIET && !tmp_int && !$past(tmp_int, 1) && !$past(tmp_int, 2) && !$past(tmp_int, 3) && !$past(tmp_int, 4), led[0]) // req: REQ-09, REQ-08
    `V_SAME(A_led_alarm_off, `T2_QUIET && tmp_int && $past(tmp_int, 1) && $past(tmp_int, 2) && $past(tmp_int, 3) && $past(tmp_int, 4), !led[0]) // req: REQ-09, REQ-08

    `V_COVER(C_alarm_led_on, led[0]) // req: REQ-09
    `V_COVER(C_int_low, !tmp_int) // req: REQ-08
    `V_COVER(C_alarm_cleared, tmp_int && !led[0] && $past(led[0], 4)) // req: REQ-09
endmodule
