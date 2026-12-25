// Simulation-only stand-ins for the Xilinx primitives and XPM macros the design uses.
// Vivado supplies the real ones in synthesis (SYNTHESIS is defined there), so none of this is built.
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
    logic [DEST_SYNC_FF-1:0] sh = '0;
    logic src_q = 1'b0;
    logic s;
    always_ff @(posedge src_clk) src_q <= src_in;
    assign s = (SRC_INPUT_REG != 0) ? src_q : src_in;
    always_ff @(posedge dest_clk) sh <= {sh[DEST_SYNC_FF-2:0], s};
    assign dest_out = sh[DEST_SYNC_FF-1];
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
        xpm_cdc_single #(.DEST_SYNC_FF(DEST_SYNC_FF), .INIT_SYNC_FF(INIT_SYNC_FF), .SIM_ASSERT_CHK(SIM_ASSERT_CHK),
            .SRC_INPUT_REG(SRC_INPUT_REG)) u_b (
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
    logic [WIDTH-1:0] gray_src = '0;
    logic [WIDTH-1:0] gray_d;
    logic [WIDTH-1:0] bin_c;
    logic [WIDTH-1:0] bin_q = '0;
    always_ff @(posedge src_clk) gray_src <= src_in_bin ^ (src_in_bin >> 1);
    xpm_cdc_array_single #(.DEST_SYNC_FF(DEST_SYNC_FF), .INIT_SYNC_FF(INIT_SYNC_FF), .SIM_ASSERT_CHK(0),
        .SRC_INPUT_REG(0), .WIDTH(WIDTH)) u_sync (
        .src_clk(src_clk), .src_in(gray_src), .dest_clk(dest_clk), .dest_out(gray_d));
    always_comb begin
        bin_c = gray_d;
        for (int i = WIDTH - 2; i >= 0; i--) bin_c[i] = bin_c[i+1] ^ gray_d[i];
    end
    always_ff @(posedge dest_clk) bin_q <= bin_c;
    assign dest_out_bin = (REG_OUTPUT != 0) ? bin_q : bin_c;
endmodule

module IBUFDS_GTE4 #(
    parameter logic REFCLK_EN_TX_PATH = 1'b0,
    parameter logic [1:0] REFCLK_HROW_CK_SEL = 2'b00,
    parameter logic [1:0] REFCLK_ICNTL_RX = 2'b00
) (
    input  logic I,
    input  logic IB,
    input  logic CEB,
    output logic O,
    output logic ODIV2
);
    assign O = I & ~CEB & ~IB;
    assign ODIV2 = I & ~CEB & ~IB;
endmodule

module BUFG_GT (
    input  logic       CE,
    input  logic [2:0] CEMASK,
    input  logic       CLR,
    input  logic [2:0] CLRMASK,
    input  logic [2:0] DIV,
    input  logic       I,
    output logic       O
);
    assign O = I & CE & ~CLR;
endmodule

// One half of the dual-handshake mux: enable flag registered on the falling edge of its own clock.
module sim_bufgctrl_half #(
    parameter logic INIT = 1'b0
) (
    input  logic clk_n,
    input  logic d,
    output logic en
);
    logic q = INIT;
    always_ff @(negedge clk_n) q <= d;
    assign en = q;
endmodule

// Glitch-free two-input clock multiplexer, modelled as the usual dual-handshake mux.
module BUFGCTRL #(
    parameter int INIT_OUT = 0,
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
    logic en0, en1, want1, d0, d1;
    assign want1 = S1 & ~S0;
    assign d0 = ~want1 & ~en1;
    assign d1 = want1 & ~en0;
    sim_bufgctrl_half #(.INIT(1'b1)) u_h0 (.clk_n(I0), .d(d0), .en(en0));
    sim_bufgctrl_half #(.INIT(1'b0)) u_h1 (.clk_n(I1), .d(d1), .en(en1));
    assign O = (I0 & en0) | (I1 & en1);
endmodule

module USR_ACCESSE2 (
    output logic [31:0] DATA,
    output logic        CFGCLK
);
    assign DATA = 32'd0;
    assign CFGCLK = 1'b0;
endmodule

`endif
