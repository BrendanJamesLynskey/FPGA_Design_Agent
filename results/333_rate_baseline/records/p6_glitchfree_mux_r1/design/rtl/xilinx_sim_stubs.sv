// Simulation-only stand-ins for the Xilinx primitives and XPM macros this design uses.
// Vivado supplies the real ones in synthesis (SYNTHESIS is defined there).
`ifndef SYNTHESIS

module IBUFDS_GTE4 #(
    parameter bit        REFCLK_EN_TX_PATH  = 1'b0,
    parameter bit [1:0]  REFCLK_HROW_CK_SEL = 2'b00,
    parameter bit [1:0]  REFCLK_ICNTL_RX    = 2'b00
) (
    output logic O,
    output logic ODIV2,
    input  logic CEB,
    input  logic I,
    input  logic IB
);
    assign O     = I;
    assign ODIV2 = I;
endmodule

module BUFG_GT (
    output logic       O,
    input  logic       CE,
    input  logic [2:0] CEMASK,
    input  logic       CLR,
    input  logic [2:0] CLRMASK,
    input  logic [2:0] DIV,
    input  logic       I
);
    assign O = I;
endmodule

// One half of the glitch-free mux: the select is taken on the falling edge of this
// half's own clock, and only while the other half is not enabled.
module bufgctrl_sim_half #(
    parameter bit INIT = 1'b0
) (
    input  logic ck,
    input  logic want,
    input  logic other,
    output logic g
);
    initial g = INIT;
    always_ff @(negedge ck) g <= want & ~other;
endmodule

// Glitch-free two-input clock mux: the output never glitches and stays low during a
// hand-over, so it is stopped for a few clocks of the slower source while switching.
module BUFGCTRL #(
    parameter int    INIT_OUT     = 0,
    parameter string PRESELECT_I0 = "FALSE",
    parameter string PRESELECT_I1 = "FALSE"
) (
    output logic O,
    input  logic CE0,
    input  logic CE1,
    input  logic I0,
    input  logic I1,
    input  logic IGNORE0,
    input  logic IGNORE1,
    input  logic S0,
    input  logic S1
);
    logic g0;
    logic g1;
    bufgctrl_sim_half #(.INIT(PRESELECT_I0 == "TRUE")) u_h0 (.ck(I0), .want(S0 & CE0), .other(g1), .g(g0));
    bufgctrl_sim_half #(.INIT(PRESELECT_I1 == "TRUE")) u_h1 (.ck(I1), .want(S1 & CE1), .other(g0), .g(g1));
    assign O = (I0 & g0) | (I1 & g1);
endmodule

module USR_ACCESSE2 (
    output logic        CFGCLK,
    output logic [31:0] DATA,
    output logic        DATAVALID
);
    assign CFGCLK    = 1'b0;
    assign DATA      = 32'd0;
    assign DATAVALID = 1'b1;
endmodule

module xpm_cdc_single #(
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 1
) (
    input  logic src_clk,
    input  logic src_in,
    input  logic dest_clk,
    output logic dest_out
);
    logic s_q = 1'b0;
    logic [DEST_SYNC_FF-1:0] sr = '0;
    always_ff @(posedge src_clk) s_q <= src_in;
    wire s = (SRC_INPUT_REG != 0) ? s_q : src_in;
    always_ff @(posedge dest_clk) sr <= {sr[DEST_SYNC_FF-2:0], s};
    assign dest_out = sr[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 1,
    parameter int WIDTH          = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out
);
    for (genvar i = 0; i < WIDTH; i++) begin : g_bit
        xpm_cdc_single #(.DEST_SYNC_FF(DEST_SYNC_FF), .INIT_SYNC_FF(INIT_SYNC_FF),
                         .SIM_ASSERT_CHK(SIM_ASSERT_CHK), .SRC_INPUT_REG(SRC_INPUT_REG)) u_b (
            .src_clk(src_clk), .src_in(src_in[i]), .dest_clk(dest_clk), .dest_out(dest_out[i]));
    end
endmodule

module xpm_cdc_gray #(
    parameter int DEST_SYNC_FF          = 4,
    parameter int INIT_SYNC_FF          = 0,
    parameter int REG_OUTPUT            = 0,
    parameter int SIM_ASSERT_CHK        = 0,
    parameter int SIM_LOSSLESS_GRAY_CHK = 0,
    parameter int WIDTH                 = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in_bin,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out_bin
);
    for (genvar i = 0; i < WIDTH; i++) begin : g_bit
        xpm_cdc_single #(.DEST_SYNC_FF(DEST_SYNC_FF), .INIT_SYNC_FF(INIT_SYNC_FF),
                         .SIM_ASSERT_CHK(SIM_ASSERT_CHK), .SRC_INPUT_REG(0)) u_b (
            .src_clk(src_clk), .src_in(src_in_bin[i]), .dest_clk(dest_clk), .dest_out(dest_out_bin[i]));
    end
endmodule

`endif
