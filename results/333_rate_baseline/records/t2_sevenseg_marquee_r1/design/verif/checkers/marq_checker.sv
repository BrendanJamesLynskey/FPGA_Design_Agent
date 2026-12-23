// Port-only checker for t2_sevenseg_marquee_top (AN outputs); attached by marq_bind.sv.
`include "v_macros.svh"

module marq_checker (
    input logic       clk,
    input logic       rst,
    input logic [7:0] AN
);
    logic seen_rst = 1'b0;
    logic past_ok  = 1'b0;

    always @(posedge clk) begin
        past_ok <= 1'b1;
        if (rst) seen_rst <= 1'b1;
    end

    wire [7:0] lit = ~AN;
    wire at_most_one = ((lit & (lit - 8'd1)) == 8'd0);

    `V_SAME(A_an_at_most_one_low, 1'b1, at_most_one) // req: REQ-14

    `V_COVER(C_an_digit0_lit, !AN[0]) // req: REQ-04
    `V_COVER(C_an_digit1_lit, !AN[1]) // req: REQ-04
    `V_COVER(C_an_digit2_lit, !AN[2]) // req: REQ-04
    `V_COVER(C_an_digit3_lit, !AN[3]) // req: REQ-04
    `V_COVER(C_an_digit4_lit, !AN[4]) // req: REQ-04
    `V_COVER(C_an_digit5_lit, !AN[5]) // req: REQ-04
    `V_COVER(C_an_digit6_lit, !AN[6]) // req: REQ-04
    `V_COVER(C_an_digit7_lit, !AN[7]) // req: REQ-04
    `V_COVER(C_an_all_off, AN == 8'hFF) // req: REQ-11
endmodule
