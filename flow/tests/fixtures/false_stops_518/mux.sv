// Brief 518: a register on a clock multiplexer's output drives its select. KIND 0: a BUFGMUX_CTRL (right). 1: a BUFGMUX, switched on CE. 2: two select registers.
// 3: as 0, and a register of the multiplexed clock also feeds a register of an input clock.
module mux #(parameter int KIND = 0) (input logic ca, cb, sel, d, output logic q, r);
    logic co, s, t;
    if (KIND == 1) begin : g BUFGMUX u (.I0(ca), .I1(cb), .S(s), .O(co)); end
    else if (KIND == 2) begin : g
        BUFGCTRL u (.I0(ca), .I1(cb), .S0(~s), .S1(t), .CE0(1'b1), .CE1(1'b1), .IGNORE0(1'b0), .IGNORE1(1'b0), .O(co)); end
    else begin : g BUFGMUX_CTRL u (.I0(ca), .I1(cb), .S(s), .O(co)); end
    always_ff @(posedge co) begin s <= sel; t <= sel & d; q <= d; end
    if (KIND == 3) begin : x always_ff @(posedge ca) r <= q; end else begin : x assign r = 1'b0; end
endmodule
