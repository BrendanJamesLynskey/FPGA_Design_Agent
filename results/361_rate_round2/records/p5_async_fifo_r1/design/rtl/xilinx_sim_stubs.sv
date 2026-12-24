// Simulation-only stand-ins for Xilinx primitives and XPM macros (Vivado supplies the real ones).
`ifndef SYNTHESIS

// Behavioural stand-in: the synchroniser chain only (the source-side register is not modelled).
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
    logic [DEST_SYNC_FF-1:0] sync = '0;
    always_ff @(posedge dest_clk) sync <= {sync[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = sync[DEST_SYNC_FF-1];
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
    logic [WIDTH-1:0] src_q = '0;
    logic [WIDTH-1:0] sync [DEST_SYNC_FF];
    always_ff @(posedge src_clk) src_q <= src_in;
    initial for (int i = 0; i < DEST_SYNC_FF; i++) sync[i] = '0;
    always_ff @(posedge dest_clk) begin
        sync[0] <= (SRC_INPUT_REG != 0) ? src_q : src_in;
        for (int i = 1; i < DEST_SYNC_FF; i++) sync[i] <= sync[i-1];
    end
    assign dest_out = sync[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    input  logic src_arst,
    input  logic dest_clk,
    output logic dest_arst
);
    logic                    arst_in;
    logic [DEST_SYNC_FF-1:0] chain = '1;
    assign arst_in = (RST_ACTIVE_HIGH != 0) ? src_arst : !src_arst;
    always_ff @(posedge dest_clk or posedge arst_in) begin
        if (arst_in) chain <= '1;
        else         chain <= {chain[DEST_SYNC_FF-2:0], 1'b0};
    end
    assign dest_arst = (RST_ACTIVE_HIGH != 0) ? chain[DEST_SYNC_FF-1] : !chain[DEST_SYNC_FF-1];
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
    logic [WIDTH-1:0] src_g = '0;
    logic [WIDTH-1:0] sync [DEST_SYNC_FF];
    logic [WIDTH-1:0] bin_c;
    logic [WIDTH-1:0] bin_q = '0;
    always_ff @(posedge src_clk) src_g <= src_in_bin ^ (src_in_bin >> 1);
    initial for (int i = 0; i < DEST_SYNC_FF; i++) sync[i] = '0;
    always_ff @(posedge dest_clk) begin
        sync[0] <= src_g;
        for (int i = 1; i < DEST_SYNC_FF; i++) sync[i] <= sync[i-1];
    end
    always_comb begin
        bin_c[WIDTH-1] = sync[DEST_SYNC_FF-1][WIDTH-1];
        for (int i = WIDTH - 2; i >= 0; i--) bin_c[i] = bin_c[i+1] ^ sync[DEST_SYNC_FF-1][i];
    end
    always_ff @(posedge dest_clk) bin_q <= bin_c;
    assign dest_out_bin = (REG_OUTPUT != 0) ? bin_q : bin_c;
endmodule

// Handshake: src_send is taken while idle, dest_req pulses for one dest_clk with dest_out valid,
// src_rcv rises when the acknowledge is back and falls after src_send drops.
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
    logic                    req_t  = 1'b0;   // toggles when a transfer is accepted
    logic                    rel_t  = 1'b0;   // follows req_t when the transfer is released: busy = req_t != rel_t
    logic                    rcv_q  = 1'b0;
    logic [WIDTH-1:0]        data_l = '0;
    logic [SRC_SYNC_FF-1:0]  ack_s  = '0;
    logic [DEST_SYNC_FF-1:0] req_s  = '0;
    logic                    req_d  = 1'b0;
    logic                    ack_t  = 1'b0;
    logic                    req_q  = 1'b0;
    logic [WIDTH-1:0]        out_q  = '0;

    always_ff @(posedge src_clk) begin
        ack_s <= {ack_s[SRC_SYNC_FF-2:0], ack_t};
        if (req_t == rel_t) begin
            rcv_q <= 1'b0;
            if (src_send) begin
                data_l <= src_in;
                req_t  <= ~req_t;
            end
        end else if (!rcv_q) begin
            if (ack_s[SRC_SYNC_FF-1] == req_t) rcv_q <= 1'b1;
        end else if (!src_send) begin
            rel_t <= req_t;
            rcv_q <= 1'b0;
        end
    end
    assign src_rcv = rcv_q;

    always_ff @(posedge dest_clk) begin
        req_s <= {req_s[DEST_SYNC_FF-2:0], req_t};
        req_d <= req_s[DEST_SYNC_FF-1];
        ack_t <= req_s[DEST_SYNC_FF-1];
        req_q <= (req_s[DEST_SYNC_FF-1] != req_d);
        if (req_s[DEST_SYNC_FF-1] != req_d) out_q <= data_l;
    end
    assign dest_req = req_q;
    assign dest_out = out_q;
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

module IBUFDS_GTE4 #(
    parameter logic       REFCLK_EN_TX_PATH = 1'b0,
    parameter logic [1:0] REFCLK_HROW_CK_SEL = 2'b00,
    parameter logic [1:0] REFCLK_ICNTL_RX = 2'b00
) (
    input  logic I,
    input  logic IB,
    input  logic CEB,
    output logic O,
    output logic ODIV2
);
    assign O     = I;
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
