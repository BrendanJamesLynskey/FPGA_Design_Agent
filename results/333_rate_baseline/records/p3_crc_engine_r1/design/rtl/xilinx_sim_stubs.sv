// Simulation-only stand-ins for Xilinx primitives and XPM macros. Vivado supplies the real ones in synthesis.
`ifndef SYNTHESIS
module BSCANE2 #(parameter int JTAG_CHAIN = 1) (
    output logic TCK, TDI, TDO, SEL, SHIFT, CAPTURE, UPDATE, DRCK, RESET, RUNTEST, TMS
);
    assign {TCK, TDI, TDO, SEL, SHIFT, CAPTURE, UPDATE, DRCK, RESET, RUNTEST, TMS} = '0;
endmodule

// CFGCLK is left out of the stand-in (the design does not use it).
module USR_ACCESSE2 (
    output logic [31:0] DATA,
    output logic        DATAVALID
);
    assign DATA = 32'h0;
    assign DATAVALID = 1'b1;
endmodule

module BUFG (input logic I, output logic O);
    assign O = I;
endmodule

// Stand-in: output clock follows the input, LOCKED rises after a few input clocks.
module MMCME4_ADV #(
    parameter real CLKIN1_PERIOD = 10.0,
    parameter real CLKFBOUT_MULT_F = 5.0,
    parameter int  DIVCLK_DIVIDE = 1,
    parameter real CLKOUT0_DIVIDE_F = 1.0
) (
    input  logic CLKIN1, CLKFBIN, RST, PWRDWN,
    output logic CLKFBOUT, CLKOUT0, LOCKED
);
    logic [3:0] lcnt = 4'd0;
    assign CLKFBOUT = CLKFBIN;
    assign CLKOUT0 = CLKIN1;
    always_ff @(posedge CLKIN1) begin
        if (RST || PWRDWN) lcnt <= 4'd0;
        else if (lcnt != 4'd15) lcnt <= lcnt + 4'd1;
    end
    assign LOCKED = (lcnt == 4'd15);
endmodule

module xpm_cdc_single #(
    parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0, parameter int SRC_INPUT_REG = 1
) (
    input  logic src_clk, src_in, dest_clk,
    output logic dest_out
);
    logic [DEST_SYNC_FF-1:0] sr = '0;
    always_ff @(posedge dest_clk) sr <= {sr[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = sr[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0, parameter int SRC_INPUT_REG = 1, parameter int WIDTH = 2
) (
    input  logic src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic dest_clk,
    output logic [WIDTH-1:0] dest_out
);
    logic [WIDTH-1:0] s1 = '0, s2 = '0;
    always_ff @(posedge dest_clk) begin s1 <= src_in; s2 <= s1; end
    assign dest_out = s2;
endmodule
`endif
