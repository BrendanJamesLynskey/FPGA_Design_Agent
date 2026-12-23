// Simulation-only stand-ins for Xilinx primitives; Vivado supplies the real ones in synthesis.
`ifndef SYNTHESIS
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
    logic [3:0] sr = 4'b0;
    always_ff @(posedge dest_clk) sr <= {sr[2:0], src_in};
    assign dest_out = sr[(DEST_SYNC_FF > 4 ? 3 : DEST_SYNC_FF - 1)];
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
    logic [WIDTH-1:0] s0 = '0;
    logic [WIDTH-1:0] s1 = '0;
    always_ff @(posedge dest_clk) begin
        s0 <= src_in;
        s1 <= s0;
    end
    assign dest_out = s1;
endmodule

module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    input  logic dest_clk,
    input  logic src_arst,
    output logic dest_arst
);
    logic [3:0] sr = 4'b0;
    always_ff @(posedge dest_clk or negedge src_arst)
        if (!src_arst) sr <= 4'b0;
        else sr <= {sr[2:0], 1'b1};
    assign dest_arst = sr[3];
endmodule

module USR_ACCESSE2 (
    output logic [31:0] DATA,
    output logic        DATAVALID
);
    assign DATA = 32'd0;
    assign DATAVALID = 1'b1;
endmodule

module MMCME4_BASE #(
    parameter real CLKFBOUT_MULT_F = 5.0,
    parameter real CLKIN1_PERIOD = 0.0,
    parameter real CLKOUT0_DIVIDE_F = 1.0,
    parameter int DIVCLK_DIVIDE = 1
) (
    input  logic CLKIN1,
    input  logic CLKFBIN,
    input  logic RST,
    input  logic PWRDWN,
    output logic CLKOUT0,
    output logic CLKFBOUT,
    output logic LOCKED
);
    assign CLKOUT0 = CLKIN1;
    assign CLKFBOUT = CLKIN1;
    assign LOCKED = ~RST;
endmodule

module BUFG (
    input  logic I,
    output logic O
);
    assign O = I;
endmodule
`endif
