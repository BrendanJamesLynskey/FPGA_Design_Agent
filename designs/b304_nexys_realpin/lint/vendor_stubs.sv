// Lint-only stand-ins for the vendor primitives this design instantiates (the real ones are Vivado primitives and XPM macros).
/* verilator lint_off UNUSEDPARAM */
/* verilator lint_off UNUSEDSIGNAL */
/* verilator lint_off DECLFILENAME */
module BUFG (input I, output O);
    assign O = I;
endmodule

module IOBUF (input I, input T, output O, inout IO);
    assign IO = T ? 1'bz : I;
    assign O = IO;
endmodule

module MMCME2_ADV #(
    parameter CLKIN1_PERIOD = 10.0, parameter real CLKFBOUT_MULT_F = 5.0, parameter integer DIVCLK_DIVIDE = 1, parameter real CLKOUT0_DIVIDE_F = 1.0
) (
    input CLKIN1, CLKIN2, CLKINSEL, CLKFBIN, RST, PWRDWN, DCLK, DEN, DWE, PSCLK, PSEN, PSINCDEC,
    input [6:0] DADDR, input [15:0] DI,
    output CLKFBOUT, CLKFBOUTB, CLKFBSTOPPED, CLKINSTOPPED, CLKOUT0, CLKOUT0B, CLKOUT1, CLKOUT1B, CLKOUT2, CLKOUT2B,
    output CLKOUT3, CLKOUT3B, CLKOUT4, CLKOUT5, CLKOUT6, LOCKED, DRDY, PSDONE, output [15:0] DO
);
    assign {CLKFBOUT, CLKFBOUTB, CLKFBSTOPPED, CLKINSTOPPED, CLKOUT0, CLKOUT0B, CLKOUT1, CLKOUT1B, CLKOUT2, CLKOUT2B,
            CLKOUT3, CLKOUT3B, CLKOUT4, CLKOUT5, CLKOUT6, LOCKED, DRDY, PSDONE, DO} = '0;
endmodule

module xpm_cdc_single #(parameter integer DEST_SYNC_FF = 4, parameter integer SIM_ASSERT_CHK = 0, parameter integer SRC_INPUT_REG = 1) (
    input src_clk, src_in, dest_clk, output dest_out
);
    assign dest_out = src_in;
endmodule

module xpm_cdc_array_single #(parameter integer DEST_SYNC_FF = 4, parameter integer SIM_ASSERT_CHK = 0, parameter integer SRC_INPUT_REG = 1,
                              parameter integer WIDTH = 2) (
    input src_clk, input [WIDTH-1:0] src_in, input dest_clk, output [WIDTH-1:0] dest_out
);
    assign dest_out = src_in;
endmodule

module XADC #(
    parameter [15:0] INIT_40 = 0, INIT_41 = 0, INIT_42 = 0
) (
    input DCLK, DEN, DWE, input [6:0] DADDR, input [15:0] DI, output [15:0] DO, output DRDY,
    input RESET, CONVST, CONVSTCLK, VP, VN, input [15:0] VAUXP, VAUXN,
    output [7:0] ALM, output OT, BUSY, output [4:0] CHANNEL, output EOC, EOS, JTAGBUSY, JTAGLOCKED, JTAGMODIFIED, output [4:0] MUXADDR
);
    assign {DO, DRDY, ALM, OT, BUSY, CHANNEL, EOC, EOS, JTAGBUSY, JTAGLOCKED, JTAGMODIFIED, MUXADDR} = '0;
endmodule
