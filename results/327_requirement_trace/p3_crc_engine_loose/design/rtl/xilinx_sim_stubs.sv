// Simulation-only stand-ins for Xilinx primitives; Vivado supplies the real ones in synthesis.
`ifndef SYNTHESIS
module xpm_cdc_single #(
    parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0, parameter int SRC_INPUT_REG = 1
) (
    input  logic src_clk, input logic src_in, input logic dest_clk, output logic dest_out
);
    logic [3:0] q;
    always_ff @(posedge dest_clk) q <= {q[2:0], src_in};
    assign dest_out = q[DEST_SYNC_FF-1];
    /* verilator lint_off UNUSEDSIGNAL */
    logic unused_ok;
    assign unused_ok = src_clk ^ q[3] ^ 1'(INIT_SYNC_FF) ^ 1'(SIM_ASSERT_CHK) ^ 1'(SRC_INPUT_REG);
    /* verilator lint_on UNUSEDSIGNAL */
endmodule

module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0, parameter int SRC_INPUT_REG = 1, parameter int WIDTH = 2
) (
    input  logic src_clk, input logic [WIDTH-1:0] src_in, input logic dest_clk, output logic [WIDTH-1:0] dest_out
);
    logic [WIDTH-1:0] q0, q1;
    always_ff @(posedge dest_clk) begin q0 <= src_in; q1 <= q0; end
    assign dest_out = q1;
    logic unused_ok;
    assign unused_ok = src_clk ^ 1'(DEST_SYNC_FF) ^ 1'(INIT_SYNC_FF) ^ 1'(SIM_ASSERT_CHK) ^ 1'(SRC_INPUT_REG);
endmodule

module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    input  logic dest_clk, input logic src_arst, output logic dest_arst
);
    logic [3:0] q;
    always_ff @(posedge dest_clk or posedge src_arst)
        if (src_arst) q <= '1; else q <= {q[2:0], 1'b0};
    assign dest_arst = q[DEST_SYNC_FF-1];
    logic unused_ok;
    assign unused_ok = q[3] ^ 1'(INIT_SYNC_FF) ^ 1'(RST_ACTIVE_HIGH);
endmodule

module USR_ACCESSE2 (output logic [31:0] DATA, output logic DATAVALID);
    assign DATA = 32'h0;
    assign DATAVALID = 1'b1;
endmodule

module BUFG (input logic I, output logic O);
    assign O = I;
endmodule

module MMCME4_BASE #(
    parameter real CLKIN1_PERIOD = 10.0, parameter real CLKFBOUT_MULT_F = 5.0,
    parameter int DIVCLK_DIVIDE = 1, parameter real CLKOUT0_DIVIDE_F = 1.0
) (
    input  logic CLKIN1, input logic CLKFBIN, input logic RST, input logic PWRDWN,
    output logic CLKOUT0, output logic CLKFBOUT, output logic LOCKED
);
    logic ck = 1'b0;
    always #5 ck = ~ck;
    assign CLKOUT0 = ck;
    assign CLKFBOUT = CLKIN1;
    assign LOCKED = ~RST;
    logic unused_ok;
    assign unused_ok = CLKFBIN ^ PWRDWN ^ 1'(CLKIN1_PERIOD > 0.0) ^ 1'(CLKFBOUT_MULT_F > 0.0)
                       ^ 1'(DIVCLK_DIVIDE) ^ 1'(CLKOUT0_DIVIDE_F > 0.0);
endmodule
`endif
