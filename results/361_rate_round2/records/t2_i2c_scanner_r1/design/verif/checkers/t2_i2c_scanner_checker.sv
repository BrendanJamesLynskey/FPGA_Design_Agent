// Port-only checker for t2_i2c_scanner_top (bound by t2_i2c_scanner_checker_bind.sv).
`include "v_macros.svh"

module t2_i2c_scanner_checker (
    input wire        clk,
    input wire        rst,
    input wire [15:0] led,
    input wire        scl,
    input wire        sda
);
    reg seen_rst = 1'b0;
    always @(posedge clk or posedge rst) begin
        if (rst) seen_rst <= 1'b1;
    end
`ifdef FORMAL
    reg past_ok = 1'b0;
    always @(posedge clk) past_ok <= 1'b1;
`endif

    `V_RST(A_reset_led_zero, led == 16'd0) // req: REQ-20c, REQ-15
    `V_SAME(A_led_bounded, 1'b1, led <= 16'd112) // req: REQ-15, REQ-13

    `V_COVER(C_led_nonzero, led != 16'd0) // req: REQ-15
    `V_COVER(C_led_full, led == 16'd112) // req: REQ-13
    `V_COVER(C_scl_low, scl == 1'b0) // req: REQ-06
    `V_COVER(C_sda_low, sda == 1'b0) // req: REQ-06b
endmodule
