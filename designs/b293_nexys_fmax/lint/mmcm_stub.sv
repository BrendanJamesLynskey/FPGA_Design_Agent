// Lint-only stand-ins for the clock primitives the top instantiates (the real ones are Vivado primitives; flow/lint.sh reads this folder).
/* verilator lint_off UNUSEDPARAM */
/* verilator lint_off UNUSEDSIGNAL */
/* verilator lint_off DECLFILENAME */
module MMCME2_BASE #(
    parameter real CLKIN1_PERIOD = 10.0, parameter real CLKFBOUT_MULT_F = 5.0, parameter int DIVCLK_DIVIDE = 1,
    parameter real CLKOUT0_DIVIDE_F = 1.0
) (
    input CLKIN1, CLKFBIN, RST, PWRDWN,
    output CLKFBOUT, CLKFBOUTB, CLKOUT0, CLKOUT0B, CLKOUT1, CLKOUT1B, CLKOUT2, CLKOUT2B, CLKOUT3, CLKOUT3B,
    output CLKOUT4, CLKOUT5, CLKOUT6, LOCKED
);
    assign {CLKFBOUT, CLKFBOUTB, CLKOUT0, CLKOUT0B, CLKOUT1, CLKOUT1B, CLKOUT2, CLKOUT2B, CLKOUT3, CLKOUT3B,
            CLKOUT4, CLKOUT5, CLKOUT6, LOCKED} = {13'b0, CLKIN1};
endmodule
module BUFG (input I, output O);
    assign O = I;
endmodule
