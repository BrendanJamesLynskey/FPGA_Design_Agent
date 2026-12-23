`include "v_macros.svh"

module p2_bram_rom_checker (
    input wire        clk,
    input wire        rst,
    input wire        h_we,
    input wire        h_re,
    input wire [31:0] h_rdata,
    input wire [1:0]  led
);
    reg seen_rst = 1'b0;
    reg past_ok  = 1'b0;
    reg re_d1 = 1'b0, re_d2 = 1'b0, re_d3 = 1'b0;

    always @(posedge clk) begin
        past_ok <= 1'b1;
        if (rst) seen_rst <= 1'b1;
        re_d1 <= h_re;
        re_d2 <= re_d1;
        re_d3 <= re_d2;
    end

    // req: REQ-43, REQ-22
    `V_NEXT(A_rdata_hold, !h_re && !re_d1 && !re_d2 && !re_d3, h_rdata == $past(h_rdata)) // req: REQ-43, REQ-22
    // req: REQ-13, REQ-37
    `V_SAME(A_led_not_both, 1'b1, !(led[0] && led[1])) // req: REQ-13, REQ-37
    // req: REQ-58
    `V_RST(A_rst_led, led == 2'b00) // req: REQ-58

    `V_COVER(C_read, h_re) // req: REQ-22
    `V_COVER(C_write, h_we) // req: REQ-21
    `V_COVER(C_busy, led[0]) // req: REQ-13
    `V_COVER(C_done, led[1]) // req: REQ-37
endmodule
