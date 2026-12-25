// Simulation-only stand-ins for Xilinx primitives and XPM macros. Vivado supplies the real ones in synthesis.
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
    logic d_in;
    if (SRC_INPUT_REG != 0) begin : g_src_reg
        logic src_q = 1'b0;
        always_ff @(posedge src_clk) src_q <= src_in;
        assign d_in = src_q;
    end else begin : g_no_src_reg
        assign d_in = src_in;
    end
    logic [DEST_SYNC_FF-1:0] sh = '0;
    always_ff @(posedge dest_clk) sh <= {sh[DEST_SYNC_FF-2:0], d_in};
    assign dest_out = sh[DEST_SYNC_FF-1];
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
    logic [WIDTH-1:0] d_in;
    if (SRC_INPUT_REG != 0) begin : g_src_reg
        logic [WIDTH-1:0] src_q = '0;
        always_ff @(posedge src_clk) src_q <= src_in;
        assign d_in = src_q;
    end else begin : g_no_src_reg
        assign d_in = src_in;
    end
    logic [WIDTH-1:0] sh [DEST_SYNC_FF];
    initial for (int i = 0; i < DEST_SYNC_FF; i++) sh[i] = '0;
    always_ff @(posedge dest_clk) begin
        sh[0] <= d_in;
        for (int i = 1; i < DEST_SYNC_FF; i++) sh[i] <= sh[i-1];
    end
    assign dest_out = sh[DEST_SYNC_FF-1];
endmodule

module USR_ACCESSE2 (
    output logic        CFGCLK,
    output logic [31:0] DATA,
    output logic        DATAVALID
);
    assign CFGCLK    = 1'b0;
    assign DATA      = 32'h0;
    assign DATAVALID = 1'b1;
endmodule

module IBUFDS_GTE4 #(
    parameter [0:0] REFCLK_EN_TX_PATH = 1'b0,
    parameter [1:0] REFCLK_HROW_CK_SEL = 2'b00,
    parameter [1:0] REFCLK_ICNTL_RX = 2'b00
) (
    input  logic I,
    input  logic IB,
    input  logic CEB,
    output logic O,
    output logic ODIV2
);
    assign O     = I & ~CEB;
    assign ODIV2 = (REFCLK_HROW_CK_SEL == 2'b00) ? (I & ~CEB) : 1'b0;
endmodule

module BUFG_GT (
    input  logic       I,
    input  logic       CE,
    input  logic       CEMASK,
    input  logic       CLR,
    input  logic       CLRMASK,
    input  logic [2:0] DIV,
    output logic       O
);
    assign O = I;
endmodule

`endif
