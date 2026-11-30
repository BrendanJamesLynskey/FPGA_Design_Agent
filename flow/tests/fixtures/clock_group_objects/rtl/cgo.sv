// brief 250: two clocks from one MMCM (100 MHz and 150 MHz from a 100 MHz input) and one unsynchronised 1-bit crossing between them.
// The clock-group variants in xdc/ say what each way of naming the MMCM outputs does to that crossing.
module cgo (
    input  logic clk_in,
    input  logic d_in,
    output logic q_out
);
    logic fb, fbb, o0, o1, ca, cb, locked;
    MMCME2_BASE #(.CLKIN1_PERIOD(10.0), .CLKFBOUT_MULT_F(9.0), .DIVCLK_DIVIDE(1), .CLKOUT0_DIVIDE_F(9.0), .CLKOUT1_DIVIDE(6)) u_mmcm (
        .CLKIN1(clk_in), .CLKFBIN(fbb), .CLKFBOUT(fb), .CLKOUT0(o0), .CLKOUT1(o1), .LOCKED(locked), .PWRDWN(1'b0), .RST(1'b0),
        .CLKOUT0B(), .CLKOUT1B(), .CLKOUT2(), .CLKOUT2B(), .CLKOUT3(), .CLKOUT3B(), .CLKOUT4(), .CLKOUT5(), .CLKOUT6(), .CLKFBOUTB());
    BUFG u_fb (.I(fb), .O(fbb));
    BUFG u_a (.I(o0), .O(ca));
    BUFG u_b (.I(o1), .O(cb));
    logic a_q, b_q;
    always_ff @(posedge ca) a_q <= d_in;
    always_ff @(posedge cb) b_q <= a_q;
    assign q_out = b_q;
endmodule
