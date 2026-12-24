// Simulation-only stand-ins for Xilinx primitives; Vivado supplies the real ones in synthesis.
`ifndef SYNTHESIS
module USR_ACCESSE2 (
    output logic [31:0] DATA,
    output logic        CFGCLK,
    output logic        DATAVALID
);
    assign DATA      = 32'h0;
    assign CFGCLK    = 1'b0;
    assign DATAVALID = 1'b1;
endmodule

module BSCANE2 #(parameter int JTAG_CHAIN = 1) (
    output logic TCK, TDI, TDO_unused, SEL, SHIFT, CAPTURE, UPDATE, DRCK, RESET, RUNTEST, TMS,
    input  logic TDO
);
    assign {TCK, TDI, TDO_unused, SEL, SHIFT, CAPTURE, UPDATE, DRCK, RESET, RUNTEST, TMS} = '0;
endmodule

module xpm_cdc_single #(
    parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0, parameter int SRC_INPUT_REG = 1
) (
    input  logic src_clk, src_in, dest_clk,
    output logic dest_out
);
    logic q1 = 1'b0, q2 = 1'b0;
    always_ff @(posedge dest_clk) begin q1 <= src_in; q2 <= q1; end
    assign dest_out = q2;
endmodule

module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0, parameter int SRC_INPUT_REG = 1, parameter int WIDTH = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out
);
    logic [WIDTH-1:0] q1 = '0, q2 = '0;
    always_ff @(posedge dest_clk) begin q1 <= src_in; q2 <= q1; end
    assign dest_out = q2;
endmodule
`endif
