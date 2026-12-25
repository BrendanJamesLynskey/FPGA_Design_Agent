// Simulation-only stand-ins for Xilinx primitives and XPM macros (Vivado supplies the real ones).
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
    logic [DEST_SYNC_FF-1:0] sr = '0;
    logic src_q = 1'b0;
    logic d;
    always_ff @(posedge src_clk) src_q <= src_in;
    assign d = (SRC_INPUT_REG != 0) ? src_q : src_in;
    always_ff @(posedge dest_clk) sr <= {sr[DEST_SYNC_FF-2:0], d};
    assign dest_out = sr[DEST_SYNC_FF-1];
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
                         .SIM_ASSERT_CHK(SIM_ASSERT_CHK), .SRC_INPUT_REG(SRC_INPUT_REG)) u_b (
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
    logic [WIDTH-1:0] sr [DEST_SYNC_FF];
    logic [WIDTH-1:0] dec;
    initial begin
        for (int i = 0; i < DEST_SYNC_FF; i++) sr[i] = '0;
    end
    always_ff @(posedge src_clk) gray_q <= src_in_bin ^ (src_in_bin >> 1);
    always_ff @(posedge dest_clk) begin
        sr[0] <= gray_q;
        for (int i = 1; i < DEST_SYNC_FF; i++) sr[i] <= sr[i-1];
    end
    always_comb begin
        dec[WIDTH-1] = sr[DEST_SYNC_FF-1][WIDTH-1];
        for (int i = WIDTH - 2; i >= 0; i--) dec[i] = dec[i+1] ^ sr[DEST_SYNC_FF-1][i];
    end
    assign dest_out_bin = dec;
endmodule

// One falling-edge flop (helper for the BUFGCTRL model).
module sim_negedge_ff (
    input  logic clk,
    input  logic d,
    output logic q
);
    logic q_r = 1'b0;
    always_ff @(negedge clk) q_r <= d;
    assign q = q_r;
endmodule

// Glitch-free clock mux model: a select takes effect at the falling edge of its own input clock,
// and a clock is enabled only when the other one is off.
module BUFGCTRL #(
    parameter int INIT_OUT = 0,
    parameter string PRESELECT_I0 = "FALSE",
    parameter string PRESELECT_I1 = "FALSE"
) (
    input  logic I0,
    input  logic I1,
    input  logic S0,
    input  logic S1,
    input  logic CE0,
    input  logic CE1,
    input  logic IGNORE0,
    input  logic IGNORE1,
    output logic O
);
    logic en0, en1;
    sim_negedge_ff u_e0 (.clk(I0), .d(S0 & CE0 & ~en1), .q(en0));
    sim_negedge_ff u_e1 (.clk(I1), .d(S1 & CE1 & ~en0), .q(en1));
    assign O = (I0 & en0) | (I1 & en1);
endmodule

// ODIV2 equals O when REFCLK_HROW_CK_SEL is 2'b00 (divide by 1).
module IBUFDS_GTE4 #(
    parameter int REFCLK_EN_TX_PATH = 0,
    parameter bit [1:0] REFCLK_HROW_CK_SEL = 2'b00,
    parameter int REFCLK_ICNTL_RX = 0
) (
    input  logic I,
    input  logic IB,
    input  logic CEB,
    output logic O,
    output logic ODIV2
);
    assign O = I & ~CEB;
    assign ODIV2 = I & ~CEB;
endmodule

// Clock buffer from the GT reference clock to the fabric clock network.
module BUFG_GT #(
    parameter int STARTUP_SYNC = 0
) (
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

module USR_ACCESSE2 (
    output logic [31:0] DATA,
    output logic        CFGCLK,
    output logic        DATAVALID
);
    assign DATA = 32'd0;
    assign CFGCLK = 1'b0;
    assign DATAVALID = 1'b1;
endmodule

`endif
