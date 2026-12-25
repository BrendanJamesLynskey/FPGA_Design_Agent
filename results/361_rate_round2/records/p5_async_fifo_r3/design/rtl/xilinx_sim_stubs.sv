// Simulation-only stand-ins for the Xilinx primitives and XPM macros (Vivado supplies the real ones).
`ifndef SYNTHESIS

module xpm_cdc_array_single #(
    parameter integer DEST_SYNC_FF = 4, parameter integer INIT_SYNC_FF = 0,
    parameter integer SIM_ASSERT_CHK = 0, parameter integer SRC_INPUT_REG = 1, parameter integer WIDTH = 2
) (
    input  logic src_clk, input logic [WIDTH-1:0] src_in, input logic dest_clk, output logic [WIDTH-1:0] dest_out
);
    logic [WIDTH*DEST_SYNC_FF-1:0] sync = '0;
    logic [WIDTH-1:0] src_q = '0;
    always_ff @(posedge src_clk) src_q <= src_in;
    always_ff @(posedge dest_clk) sync <= {sync[WIDTH*(DEST_SYNC_FF-1)-1:0], (SRC_INPUT_REG != 0) ? src_q : src_in};
    assign dest_out = sync[WIDTH*DEST_SYNC_FF-1 -: WIDTH];
endmodule

// the single-bit macro is the one-bit array macro
module xpm_cdc_single #(
    parameter integer DEST_SYNC_FF = 4, parameter integer INIT_SYNC_FF = 0,
    parameter integer SIM_ASSERT_CHK = 0, parameter integer SRC_INPUT_REG = 1
) (
    input  logic src_clk, input logic src_in, input logic dest_clk, output logic dest_out
);
    xpm_cdc_array_single #(
        .DEST_SYNC_FF(DEST_SYNC_FF), .INIT_SYNC_FF(INIT_SYNC_FF), .SIM_ASSERT_CHK(SIM_ASSERT_CHK),
        .SRC_INPUT_REG(SRC_INPUT_REG), .WIDTH(1)
    ) u_arr (.src_clk(src_clk), .src_in(src_in), .dest_clk(dest_clk), .dest_out(dest_out));
endmodule

module xpm_cdc_gray #(
    parameter integer DEST_SYNC_FF = 4, parameter integer INIT_SYNC_FF = 0, parameter integer REG_OUTPUT = 0,
    parameter integer SIM_ASSERT_CHK = 0, parameter integer SIM_LOSSLESS_GRAY_CHK = 0, parameter integer WIDTH = 2
) (
    input  logic src_clk, input logic [WIDTH-1:0] src_in_bin, input logic dest_clk, output logic [WIDTH-1:0] dest_out_bin
);
    logic [WIDTH-1:0] gray_src = '0;
    logic [WIDTH*DEST_SYNC_FF-1:0] sync = '0;
    logic [WIDTH-1:0] g_d, bin_d;
    always_ff @(posedge src_clk) gray_src <= src_in_bin ^ (src_in_bin >> 1);
    always_ff @(posedge dest_clk) sync <= {sync[WIDTH*(DEST_SYNC_FF-1)-1:0], gray_src};
    assign g_d = sync[WIDTH*DEST_SYNC_FF-1 -: WIDTH];
    always_comb begin
        bin_d[WIDTH-1] = g_d[WIDTH-1];
        for (int i = WIDTH - 2; i >= 0; i--) bin_d[i] = bin_d[i+1] ^ g_d[i];
    end
    assign dest_out_bin = bin_d;
endmodule

module xpm_cdc_handshake #(
    parameter integer DEST_EXT_HSK = 1, parameter integer DEST_SYNC_FF = 4, parameter integer INIT_SYNC_FF = 0,
    parameter integer SIM_ASSERT_CHK = 0, parameter integer SRC_SYNC_FF = 4, parameter integer WIDTH = 1
) (
    input  logic src_clk, input logic [WIDTH-1:0] src_in, input logic src_send, output logic src_rcv,
    input  logic dest_clk, output logic [WIDTH-1:0] dest_out, output logic dest_req, input logic dest_ack
);
    logic req_lvl = 1'b0, ack_lvl = 1'b0, req_prev = 1'b0;
    logic [WIDTH-1:0] data_q = '0;
    logic [SRC_SYNC_FF-1:0] ack_sync = '0;
    logic [DEST_SYNC_FF-1:0] req_sync = '0;
    logic ack_s, req_d;
    assign ack_s = ack_sync[SRC_SYNC_FF-1];
    assign req_d = req_sync[DEST_SYNC_FF-1];
    always_ff @(posedge src_clk) begin
        ack_sync <= {ack_sync[SRC_SYNC_FF-2:0], ack_lvl};
        if (!req_lvl) begin
            if (src_send && !ack_s) begin req_lvl <= 1'b1; data_q <= src_in; end
        end else if (ack_s && !src_send) req_lvl <= 1'b0;
    end
    always_ff @(posedge dest_clk) begin
        req_sync <= {req_sync[DEST_SYNC_FF-2:0], req_lvl};
        req_prev <= req_d;
        if (DEST_EXT_HSK != 0) ack_lvl <= req_d ? (ack_lvl | dest_ack) : 1'b0;
        else ack_lvl <= req_d;
    end
    assign src_rcv  = ack_s;
    assign dest_out = data_q;
    assign dest_req = (DEST_EXT_HSK != 0) ? (req_d & ~ack_lvl) : (req_d & ~req_prev);
endmodule

// asynchronous assert, synchronous release; the last stage is a separate register so the
// asynchronously used output is not also shifted as data
module xpm_cdc_async_rst #(
    parameter integer DEST_SYNC_FF = 4, parameter integer INIT_SYNC_FF = 0, parameter integer RST_ACTIVE_HIGH = 0
) (
    output logic dest_arst, input logic dest_clk, input logic src_arst
);
    logic [DEST_SYNC_FF-2:0] pre = '0;
    logic last = 1'b0;
    logic a;
    assign a = (RST_ACTIVE_HIGH != 0) ? src_arst : ~src_arst;
    always_ff @(posedge dest_clk or posedge a) begin
        if (a) begin
            pre  <= '1;
            last <= 1'b1;
        end else begin
            pre  <= {pre[DEST_SYNC_FF-3:0], 1'b0};
            last <= pre[DEST_SYNC_FF-2];
        end
    end
    assign dest_arst = (RST_ACTIVE_HIGH != 0) ? last : ~last;
endmodule

module IBUFDS_GTE4 #(
    parameter [0:0] REFCLK_EN_TX_PATH = 1'b0, parameter [1:0] REFCLK_HROW_CK_SEL = 2'b00,
    parameter [1:0] REFCLK_ICNTL_RX = 2'b00
) (
    input logic I, input logic IB, input logic CEB, output logic ODIV2
);
    assign ODIV2 = I;
endmodule

module BUFG_GT (
    input logic I, input logic CE, input logic CEMASK, input logic CLR, input logic CLRMASK,
    input logic [2:0] DIV, output logic O
);
    assign O = I;
endmodule

module USR_ACCESSE2 (
    output logic [31:0] DATA
);
    assign DATA = 32'd0;
endmodule

`endif
