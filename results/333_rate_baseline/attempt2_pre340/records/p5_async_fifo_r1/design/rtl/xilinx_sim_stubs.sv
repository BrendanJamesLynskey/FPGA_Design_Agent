// Simulation-only stand-ins for the Xilinx primitives and XPM macros the design instantiates.
// Vivado supplies the real ones in synthesis (SYNTHESIS is defined), so this file is empty there.
`ifndef SYNTHESIS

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
    logic [WIDTH-1:0]               src_q = '0;
    logic [DEST_SYNC_FF*WIDTH-1:0]  s = '0;
    logic [WIDTH-1:0]               d;
    always_ff @(posedge src_clk) src_q <= src_in;
    assign d = (SRC_INPUT_REG != 0) ? src_q : src_in;
    always_ff @(posedge dest_clk) s <= {s[(DEST_SYNC_FF-1)*WIDTH-1:0], d};
    assign dest_out = s[DEST_SYNC_FF*WIDTH-1 -: WIDTH];
endmodule

// single-bit level crossing: the one-bit case of the array synchroniser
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
    xpm_cdc_array_single #(.DEST_SYNC_FF(DEST_SYNC_FF), .INIT_SYNC_FF(INIT_SYNC_FF), .SIM_ASSERT_CHK(SIM_ASSERT_CHK),
                           .SRC_INPUT_REG(SRC_INPUT_REG), .WIDTH(1)) u_one (
        .src_clk(src_clk), .src_in(src_in), .dest_clk(dest_clk), .dest_out(dest_out));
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
    logic [WIDTH-1:0]              g_src = '0;
    logic [DEST_SYNC_FF*WIDTH-1:0] chain = '0;
    logic [WIDTH-1:0]              g_dst;
    logic [WIDTH-1:0]              bin_c;
    logic [WIDTH-1:0]              bin_q = '0;

    function automatic logic [WIDTH-1:0] g2b(input logic [WIDTH-1:0] g);
        logic [WIDTH-1:0] b;
        b = g;
        for (int sh = 1; sh < WIDTH; sh = sh * 2) b = b ^ (b >> sh);
        return b;
    endfunction

    always_ff @(posedge src_clk) g_src <= src_in_bin ^ (src_in_bin >> 1);
    always_ff @(posedge dest_clk) begin
        chain <= {chain[(DEST_SYNC_FF-1)*WIDTH-1:0], g_src};
        bin_q <= bin_c;
    end
    assign g_dst = chain[DEST_SYNC_FF*WIDTH-1 -: WIDTH];
    assign bin_c = g2b(g_dst);
    assign dest_out_bin = (REG_OUTPUT != 0) ? bin_q : bin_c;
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
    logic                    a;
    logic [DEST_SYNC_FF-1:0] ch = '0;
    assign a = (RST_ACTIVE_HIGH != 0) ? src_arst : ~src_arst;
    always_ff @(posedge dest_clk or posedge a) begin
        if (a) ch <= '1;
        else   ch <= {ch[DEST_SYNC_FF-2:0], 1'b0};
    end
    assign dest_arst = (RST_ACTIVE_HIGH != 0) ? ch[DEST_SYNC_FF-1] : ~ch[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_handshake #(
    parameter int DEST_EXT_HSK = 1,
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_SYNC_FF = 4,
    parameter int WIDTH = 1
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             src_send,
    output logic             src_rcv,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out,
    output logic             dest_req,
    input  logic             dest_ack
);
    logic [DEST_SYNC_FF-1:0] req_s = '0;
    logic [SRC_SYNC_FF-1:0]  ack_s = '0;
    logic                    req_q = 1'b0;
    logic                    rise;
    initial begin
        dest_out = '0;
        dest_req = 1'b0;
    end
    assign rise = req_s[DEST_SYNC_FF-1] && !req_q;
    always_ff @(posedge dest_clk) begin
        req_s    <= {req_s[DEST_SYNC_FF-2:0], src_send};
        req_q    <= req_s[DEST_SYNC_FF-1];
        dest_req <= rise;
        if (rise) dest_out <= src_in;
    end
    always_ff @(posedge src_clk) ack_s <= {ack_s[SRC_SYNC_FF-2:0], req_s[DEST_SYNC_FF-1]};
    assign src_rcv = ack_s[SRC_SYNC_FF-1];
endmodule

module USR_ACCESSE2 (
    output logic [31:0] DATA,
    output logic        DATAVALID
);
    assign DATA = 32'h0;
    assign DATAVALID = 1'b1;
endmodule

module IBUFDS_GTE4 #(
    parameter logic [0:0] REFCLK_EN_TX_PATH = 1'b0,
    parameter logic [1:0] REFCLK_HROW_CK_SEL = 2'b00,
    parameter logic [1:0] REFCLK_ICNTL_RX = 2'b00
) (
    input  logic I,
    input  logic IB,
    input  logic CEB,
    output logic O,
    output logic ODIV2
);
    assign O = I;
    assign ODIV2 = I;
endmodule

module BUFG_GT (
    input  logic       CE,
    input  logic       CEMASK,
    input  logic       CLR,
    input  logic       CLRMASK,
    input  logic [2:0] DIV,
    input  logic       I,
    output logic       O
);
    assign O = I;
endmodule

`endif
