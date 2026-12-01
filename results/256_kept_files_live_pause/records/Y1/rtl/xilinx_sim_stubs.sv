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
    /* verilator lint_off UNUSEDSIGNAL */
    logic unused_ok;
    assign unused_ok = src_clk;
    /* verilator lint_on UNUSEDSIGNAL */
    logic [DEST_SYNC_FF-1:0] sr;
    always_ff @(posedge dest_clk) sr <= {sr[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = sr[DEST_SYNC_FF-1];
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
    /* verilator lint_off UNUSEDSIGNAL */
    logic unused_ok;
    assign unused_ok = src_clk;
    /* verilator lint_on UNUSEDSIGNAL */
    logic [WIDTH-1:0] s0, s1;
    always_ff @(posedge dest_clk) begin s0 <= src_in; s1 <= s0; end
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
    logic [DEST_SYNC_FF-1:0] sr;
    logic active;
    assign active = (RST_ACTIVE_HIGH != 0) ? src_arst : ~src_arst;
    always_ff @(posedge dest_clk or posedge active) begin
        if (active) sr <= {DEST_SYNC_FF{(RST_ACTIVE_HIGH != 0)}};
        else sr <= {sr[DEST_SYNC_FF-2:0], (RST_ACTIVE_HIGH == 0)};
    end
    assign dest_arst = sr[DEST_SYNC_FF-1];
endmodule

module BUFG (
    output logic O,
    input  logic I
);
    assign O = I;
endmodule

module MMCME4_BASE #(
    parameter real CLKFBOUT_MULT_F = 5.0,
    parameter real CLKIN1_PERIOD = 0.0,
    parameter real CLKOUT0_DIVIDE_F = 1.0,
    parameter int  DIVCLK_DIVIDE = 1
) (
    input  logic CLKIN1,
    input  logic CLKFBIN,
    input  logic RST,
    input  logic PWRDWN,
    output logic CLKOUT0,
    output logic CLKFBOUT,
    output logic LOCKED
);
    /* verilator lint_off UNUSEDSIGNAL */
    logic unused_ok;
    assign unused_ok = &{CLKIN1, CLKFBIN, RST, PWRDWN};
    /* verilator lint_on UNUSEDSIGNAL */
    logic c = 1'b0;
    always #3.2 c = ~c;
    assign CLKOUT0 = c;
    assign CLKFBOUT = c;
    assign LOCKED = 1'b1;
endmodule

module USR_ACCESSE2 (
    output logic [31:0] DATA,
    output logic        DATAVALID,
    output logic        CFGCLK
);
    assign DATA = 32'h0;
    assign DATAVALID = 1'b1;
    assign CFGCLK = 1'b0;
endmodule
`endif
