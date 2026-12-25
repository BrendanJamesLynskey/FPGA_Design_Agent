// Simulation-only stand-ins for Xilinx primitives and XPM macros. Vivado supplies the real ones.
// Stubs for IBUFDS_GTE4, USR_ACCESSE2 omit output pins the design leaves open (O, CFGCLK, DATAVALID), so no open pin appears in the RTL.
// Each XPM stub is built from single-clock helper modules, so no stub module has registers on two clocks.
`ifndef SYNTHESIS

module sim_stub_reg #(
    parameter int WIDTH = 1
) (
    input  logic             clk,
    input  logic [WIDTH-1:0] d,
    output logic [WIDTH-1:0] q
);
    logic [WIDTH-1:0] r = '0;
    always_ff @(posedge clk) r <= d;
    assign q = r;
endmodule

module sim_stub_chain #(
    parameter int WIDTH = 1,
    parameter int STAGES = 3
) (
    input  logic             clk,
    input  logic [WIDTH-1:0] d,
    output logic [WIDTH-1:0] q
);
    logic [WIDTH-1:0] ch [STAGES];
    initial for (int j = 0; j < STAGES; j++) ch[j] = '0;
    always_ff @(posedge clk) begin
        ch[0] <= d;
        for (int i = 1; i < STAGES; i++) ch[i] <= ch[i-1];
    end
    assign q = ch[STAGES-1];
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
    logic s_q;
    logic s_sel;
    sim_stub_reg #(.WIDTH(1)) u_src (.clk(src_clk), .d(src_in), .q(s_q));
    assign s_sel = (SRC_INPUT_REG != 0) ? s_q : src_in;
    sim_stub_chain #(.WIDTH(1), .STAGES(DEST_SYNC_FF)) u_dst (.clk(dest_clk), .d(s_sel), .q(dest_out));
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
    logic [WIDTH-1:0] s_q;
    logic [WIDTH-1:0] s_sel;
    sim_stub_reg #(.WIDTH(WIDTH)) u_src (.clk(src_clk), .d(src_in), .q(s_q));
    assign s_sel = (SRC_INPUT_REG != 0) ? s_q : src_in;
    sim_stub_chain #(.WIDTH(WIDTH), .STAGES(DEST_SYNC_FF)) u_dst (.clk(dest_clk), .d(s_sel), .q(dest_out));
endmodule

module xpm_cdc_gray #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int REG_OUTPUT = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SIM_LOSSLESS_GRAY_CHK = 0,
    parameter int WIDTH = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in_bin,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out_bin
);
    logic [WIDTH-1:0] gray_d;
    logic [WIDTH-1:0] gray_src;
    logic [WIDTH-1:0] gray_dst;
    logic [WIDTH-1:0] bin_c;
    assign gray_d = src_in_bin ^ (src_in_bin >> 1);
    sim_stub_reg #(.WIDTH(WIDTH)) u_src (.clk(src_clk), .d(gray_d), .q(gray_src));
    sim_stub_chain #(.WIDTH(WIDTH), .STAGES(DEST_SYNC_FF)) u_dst (.clk(dest_clk), .d(gray_src), .q(gray_dst));
    always_comb begin
        bin_c[WIDTH-1] = gray_dst[WIDTH-1];
        for (int i = WIDTH - 2; i >= 0; i--) bin_c[i] = bin_c[i+1] ^ gray_dst[i];
    end
    assign dest_out_bin = bin_c;
endmodule

module IBUFDS_GTE4 #(
    parameter bit [0:0] REFCLK_EN_TX_PATH = 1'b0,
    parameter bit [1:0] REFCLK_HROW_CK_SEL = 2'b00,
    parameter bit [1:0] REFCLK_ICNTL_RX = 2'b00
) (
    input  logic I,
    input  logic IB,
    input  logic CEB,
    output logic ODIV2
);
    assign ODIV2 = I & ~IB & ~CEB;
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

module BUFG (
    input  logic I,
    output logic O
);
    assign O = I;
endmodule

module USR_ACCESSE2 (
    output logic [31:0] DATA
);
    assign DATA = 32'h0;
endmodule

`endif
