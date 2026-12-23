// Port-only checker for p2_bram_rom_core (properties through v_macros.svh)
`include "v_macros.svh"

module p2_bram_rom_checker (
    input logic        clk,
    input logic        rst,
    input logic        h_we,
    input logic        h_re,
    input logic [11:0] h_addr,
    input logic [31:0] h_wdata,
    input logic [31:0] h_rdata,
    input logic [1:0]  led
);
    logic seen_rst = 1'b0;
    logic past_ok = 1'b0;
    logic re_d1 = 1'b0;
    logic re_d2 = 1'b0;

    always @(posedge clk) begin
        if (rst) seen_rst <= 1'b1;
        past_ok <= 1'b1;
        re_d1 <= h_re;
        re_d2 <= re_d1;
    end

    // h_rdata holds until the next h_re (shown within 2 clocks)
    `V_NEXT(A_rdata_hold, !h_re && !re_d1 && !re_d2, h_rdata == $past(h_rdata)) // req: REQ-45, REQ-27
    // BUSY and DONE are never both set
    `V_SAME(A_led_excl, 1'b1, !(led[0] && led[1])) // req: REQ-15, REQ-16

    `V_COVER(C_busy, led[0]) // req: REQ-15
    `V_COVER(C_done, led[1]) // req: REQ-16
    `V_COVER(C_we, h_we) // req: REQ-26
    `V_COVER(C_re, h_re) // req: REQ-27
endmodule
