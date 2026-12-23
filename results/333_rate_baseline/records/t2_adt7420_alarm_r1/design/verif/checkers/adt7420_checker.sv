// Port-only checker for the alarm path (bound to t2_adt7420_alarm_top by adt7420_bind.sv).
`include "v_macros.svh"

module adt7420_checker (
    input wire        clk,
    input wire        resetn,
    input wire        tmp_int,
    input wire [15:0] led
);
    wire rst = ~resetn;
    reg  seen_rst = 1'b0;
    reg  past_ok  = 1'b0;
    reg [3:0] int_hist = 4'b1111;
    reg [3:0] rcnt     = 4'd0;

    always @(posedge clk) begin
        past_ok  <= 1'b1;
        if (rst) seen_rst <= 1'b1;
        int_hist <= {int_hist[2:0], tmp_int};
        if (rst) rcnt <= 4'd0;
        else if (rcnt != 4'd15) rcnt <= rcnt + 4'd1;
    end

    wire settled = (rcnt == 4'd15);

    `V_SAME(A_led_upper_zero, 1'b1, led[15:1] == 15'd0) // req: REQ-14
    `V_SAME(A_led_follows_low, settled && (int_hist == 4'b0000), led[0] == 1'b1) // req: REQ-12, REQ-14
    `V_SAME(A_led_follows_high, settled && (int_hist == 4'b1111), led[0] == 1'b0) // req: REQ-13, REQ-14
    `V_RST(A_led_reset, led == 16'd0) // req: REQ-30

    `V_COVER(C_alarm_active, led[0]) // req: REQ-12
    `V_COVER(C_alarm_idle, settled && !led[0]) // req: REQ-13
endmodule
