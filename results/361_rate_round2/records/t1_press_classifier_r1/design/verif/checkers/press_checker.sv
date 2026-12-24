`include "v_macros.svh"

// Port-only checker for t1_press_classifier_top (bound in press_checker_bind.sv).
module press_checker (
    input logic        clk,
    input logic        rstn,
    input logic [15:0] LED
);
    wire  rst = ~rstn;
    logic seen_rst = 1'b0;
    logic past_ok  = 1'b0;

    always @(posedge clk or negedge rstn) begin
        if (!rstn) seen_rst <= 1'b1;
    end
    always @(posedge clk) past_ok <= 1'b1;

    `V_SAME(A_led_mid_off, 1'b1, LED[7:2] == 6'd0)          // req: REQ-11
    `V_RST(A_led_after_reset, LED == 16'd0)                  // req: REQ-12
    `V_COVER(C_led0_on, LED[0])                              // req: REQ-08
    `V_COVER(C_led1_on, LED[1])                              // req: REQ-09
    `V_COVER(C_count_byte_nonzero, LED[15:8] != 8'd0)        // req: REQ-10
endmodule
