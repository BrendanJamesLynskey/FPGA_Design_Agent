// Simulation-only stand-ins for the Xilinx primitives and XPM macros the design uses.
// Vivado supplies the real ones in synthesis (SYNTHESIS is defined there).
`ifndef SYNTHESIS

module xpm_cdc_single #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG = 1,
    parameter int VERSION = 0
) (
    input  logic src_clk,
    input  logic src_in,
    input  logic dest_clk,
    output logic dest_out
);
    logic src_q = 1'b0;
    logic [DEST_SYNC_FF-1:0] sync_q = '0;
    always_ff @(posedge src_clk) src_q <= src_in;
    wire d_in = (SRC_INPUT_REG != 0) ? src_q : src_in;
    always_ff @(posedge dest_clk) sync_q <= {sync_q[DEST_SYNC_FF-2:0], d_in};
    assign dest_out = sync_q[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG = 1,
    parameter int VERSION = 0,
    parameter int WIDTH = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out
);
    for (genvar i = 0; i < WIDTH; i++) begin : g_bit
        xpm_cdc_single #(.DEST_SYNC_FF(DEST_SYNC_FF), .INIT_SYNC_FF(INIT_SYNC_FF),
                         .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(SRC_INPUT_REG)) u_b (
            .src_clk(src_clk), .src_in(src_in[i]), .dest_clk(dest_clk), .dest_out(dest_out[i]));
    end
endmodule

module xpm_cdc_gray #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int REG_OUTPUT = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SIM_LOSSLESS_GRAY_CHK = 0,
    parameter int VERSION = 0,
    parameter int WIDTH = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in_bin,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out_bin
);
    logic [WIDTH-1:0] gray_q = '0;
    logic [WIDTH-1:0] gray_d;
    logic [WIDTH-1:0] bin_c;
    always_ff @(posedge src_clk) gray_q <= src_in_bin ^ (src_in_bin >> 1);
    xpm_cdc_array_single #(.DEST_SYNC_FF(DEST_SYNC_FF), .INIT_SYNC_FF(INIT_SYNC_FF),
                           .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0), .WIDTH(WIDTH)) u_sync (
        .src_clk(src_clk), .src_in(gray_q), .dest_clk(dest_clk), .dest_out(gray_d));
    always_comb begin
        bin_c = gray_d;
        for (int i = 1; i < WIDTH; i++) bin_c[WIDTH-1-i] = bin_c[WIDTH-i] ^ gray_d[WIDTH-1-i];
    end
    assign dest_out_bin = bin_c;
endmodule

// One half of the glitch-free mux: the enable flop of one input, clocked by that input only.
module sim_bufgctrl_half #(
    parameter bit INIT_EN = 1'b0
) (
    input  logic clk_in,
    input  logic want,
    input  logic other_en,
    input  logic ignore,
    output logic en
);
    logic en_q = INIT_EN;
    always_ff @(negedge clk_in) en_q <= (want & ~other_en) | (ignore & want);
    assign en = en_q;
endmodule

// BUFGCTRL: classic glitch-free two-clock mux. S0 selects I0, S1 selects I1.
module BUFGCTRL #(
    parameter int INIT_OUT = 0,
    parameter PRESELECT_I0 = "FALSE",
    parameter PRESELECT_I1 = "FALSE"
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
    logic en0, en1;
    sim_bufgctrl_half #(.INIT_EN(PRESELECT_I0 == "TRUE")) u_h0 (
        .clk_in(I0), .want(CE0 & S0), .other_en(en1), .ignore(IGNORE0), .en(en0));
    sim_bufgctrl_half #(.INIT_EN(PRESELECT_I1 == "TRUE")) u_h1 (
        .clk_in(I1), .want(CE1 & S1), .other_en(en0), .ignore(IGNORE1), .en(en1));
    assign O = (I0 & en0) | (I1 & en1);
endmodule

module IBUFDS_GTE4 #(
    parameter [0:0] REFCLK_EN_TX_PATH = 1'b0,
    parameter [1:0] REFCLK_HROW_CK_SEL = 2'b00,
    parameter [1:0] REFCLK_ICNTL_RX = 2'b00
) (
    output logic O,
    output logic ODIV2,
    input  logic CEB,
    input  logic I,
    input  logic IB
);
    assign O = I & ~CEB;
    assign ODIV2 = I & ~CEB;
endmodule

module BUFG_GT #(
    parameter int SIM_DEVICE = 0,
    parameter STARTUP_RATE = "FALSE"
) (
    output logic O,
    input  logic CE,
    input  logic CEMASK,
    input  logic CLR,
    input  logic CLRMASK,
    input  logic [2:0] DIV,
    input  logic I
);
    assign O = I & CE;
endmodule

module USR_ACCESSE2 (
    output logic        CFGCLK,
    output logic [31:0] DATA,
    output logic        DATAVALID
);
    assign CFGCLK = 1'b0;
    assign DATA = 32'h0;
    assign DATAVALID = 1'b1;
endmodule

`endif
