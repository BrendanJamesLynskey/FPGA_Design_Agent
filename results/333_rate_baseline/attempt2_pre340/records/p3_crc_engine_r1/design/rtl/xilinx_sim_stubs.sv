// Simulation-only stand-ins for Xilinx primitives; Vivado supplies the real ones in synthesis.
`ifndef SYNTHESIS
module USR_ACCESSE2 (
    output logic        CFGCLK,
    output logic [31:0] DATA,
    output logic        DATAVALID
);
    assign CFGCLK    = 1'b0;
    assign DATA      = 32'h0;
    assign DATAVALID = 1'b1;
endmodule

module xpm_cdc_single #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG = 1
) (
    input  logic src_clk,
    input  logic src_in,
    input  logic dest_clk,
    output logic dest_out
);
    logic [DEST_SYNC_FF-1:0] sr = '0;
    always_ff @(posedge dest_clk) sr <= {sr[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = sr[DEST_SYNC_FF-1];
    logic unused_src;
    assign unused_src = &{1'b0, src_clk, INIT_SYNC_FF[0], SIM_ASSERT_CHK[0], SRC_INPUT_REG[0]};
endmodule

module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG = 1,
    parameter int WIDTH = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out
);
    logic [WIDTH-1:0] sr [DEST_SYNC_FF];
    always_ff @(posedge dest_clk) begin
        sr[0] <= src_in;
        for (int i = 1; i < DEST_SYNC_FF; i++) sr[i] <= sr[i-1];
    end
    assign dest_out = sr[DEST_SYNC_FF-1];
    logic unused_src;
    assign unused_src = &{1'b0, src_clk, INIT_SYNC_FF[0], SIM_ASSERT_CHK[0], SRC_INPUT_REG[0]};
endmodule

module MMCME4_BASE #(
    parameter real CLKFBOUT_MULT_F = 5.0,
    parameter real CLKIN1_PERIOD = 0.0,
    parameter real CLKOUT0_DIVIDE_F = 1.0,
    parameter int  DIVCLK_DIVIDE = 1
) (
    input  logic CLKIN1,
    input  logic CLKFBIN,
    input  logic PWRDWN,
    input  logic RST,
    output logic CLKFBOUT,
    output logic CLKOUT0,
    output logic LOCKED
);
    assign CLKFBOUT = CLKIN1;
    assign CLKOUT0  = CLKIN1;
    assign LOCKED   = 1'b1;
    logic unused_in;
    assign unused_in = &{1'b0, CLKFBIN, PWRDWN, RST};
endmodule

module BUFG (
    input  logic I,
    output logic O
);
    assign O = I;
endmodule
`endif
