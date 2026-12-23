// Simulation-only stand-ins for the Xilinx primitives and XPM macros used by the design.
// Vivado supplies the real ones in synthesis (SYNTHESIS is defined there).
// Only the ports the design connects are modelled.
`ifndef SYNTHESIS

// Reset synchroniser: asynchronous assert, synchronous release.
module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF    = 4,
    parameter int INIT_SYNC_FF    = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    input  logic dest_clk,
    input  logic src_arst,
    output logic dest_arst
);
    logic [DEST_SYNC_FF-1:0] chain;
    logic                    arst;
    assign arst = (RST_ACTIVE_HIGH != 0) ? src_arst : ~src_arst;
    always_ff @(posedge dest_clk or posedge arst) begin
        if (arst) chain <= '1;
        else      chain <= {chain[DEST_SYNC_FF-2:0], 1'b0};
    end
    assign dest_arst = (RST_ACTIVE_HIGH != 0) ? chain[DEST_SYNC_FF-1] : ~chain[DEST_SYNC_FF-1];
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
    logic [WIDTH-1:0]                    src_q = '0;
    logic [DEST_SYNC_FF-1:0][WIDTH-1:0]  ch    = '0;
    logic [WIDTH-1:0]                    d;
    always_ff @(posedge src_clk) src_q <= src_in;
    assign d = (SRC_INPUT_REG != 0) ? src_q : src_in;
    always_ff @(posedge dest_clk) ch <= {ch[DEST_SYNC_FF-2:0], d};
    assign dest_out = ch[DEST_SYNC_FF-1];
endmodule

// Single-bit synchroniser: the array synchroniser with a width of one.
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
    xpm_cdc_array_single #(.DEST_SYNC_FF(DEST_SYNC_FF), .INIT_SYNC_FF(INIT_SYNC_FF),
                           .SIM_ASSERT_CHK(SIM_ASSERT_CHK), .SRC_INPUT_REG(SRC_INPUT_REG), .WIDTH(1)) u_arr (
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
    logic [WIDTH-1:0]                   g_src = '0;
    logic [DEST_SYNC_FF-1:0][WIDTH-1:0] ch    = '0;
    logic [WIDTH-1:0]                   g_dst;
    logic [WIDTH-1:0]                   b;
    always_ff @(posedge src_clk) g_src <= src_in_bin ^ (src_in_bin >> 1);
    always_ff @(posedge dest_clk) ch <= {ch[DEST_SYNC_FF-2:0], g_src};
    assign g_dst = ch[DEST_SYNC_FF-1];
    always_comb begin
        b[WIDTH-1] = g_dst[WIDTH-1];
        for (int i = WIDTH - 2; i >= 0; i--) b[i] = b[i+1] ^ g_dst[i];
    end
    assign dest_out_bin = b;
endmodule

// Handshake bus crossing, internal handshake (DEST_EXT_HSK = 0): dest_req is high for one clock
// when the data on dest_out is new.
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
    input  logic             dest_ack,
    output logic             dest_req,
    output logic [WIDTH-1:0] dest_out
);
    logic [WIDTH-1:0]        data_q = '0;
    logic                    sent = 1'b0;
    logic [DEST_SYNC_FF-1:0] req_ch = '0;
    logic                    req_prev = 1'b0;
    logic                    ack_l = 1'b0;
    logic [SRC_SYNC_FF-1:0]  ack_ch = '0;
    always_ff @(posedge src_clk) begin
        if (src_send) begin
            if (!sent && !ack_ch[SRC_SYNC_FF-1]) begin
                sent   <= 1'b1;
                data_q <= src_in;
            end
        end else begin
            sent <= 1'b0;
        end
        ack_ch <= {ack_ch[SRC_SYNC_FF-2:0], ack_l};
    end
    always_ff @(posedge dest_clk) begin
        req_ch   <= {req_ch[DEST_SYNC_FF-2:0], sent};
        req_prev <= req_ch[DEST_SYNC_FF-1];
        ack_l    <= req_ch[DEST_SYNC_FF-1];
    end
    assign src_rcv  = ack_ch[SRC_SYNC_FF-1];
    assign dest_req = req_ch[DEST_SYNC_FF-1] & ~req_prev;
    assign dest_out = data_q;
endmodule

module IBUFDS_GTE4 #(
    parameter bit       REFCLK_EN_TX_PATH = 1'b0,
    parameter bit [1:0] REFCLK_HROW_CK_SEL = 2'b00,
    parameter bit [1:0] REFCLK_ICNTL_RX = 2'b00
) (
    input  logic I,
    input  logic IB,
    input  logic CEB,
    output logic ODIV2
);
    assign ODIV2 = I;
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

module USR_ACCESSE2 (
    output logic [31:0] DATA
);
    assign DATA = 32'h0;
endmodule

`endif
