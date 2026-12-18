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
    logic [DEST_SYNC_FF-1:0] sr;
    initial sr = '0;
    always_ff @(posedge dest_clk) sr <= {sr[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = sr[DEST_SYNC_FF-1];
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
    logic [WIDTH-1:0] sr [DEST_SYNC_FF];
    initial for (int i = 0; i < DEST_SYNC_FF; i++) sr[i] = '0;
    always_ff @(posedge dest_clk) begin
        sr[0] <= src_in;
        for (int i = 1; i < DEST_SYNC_FF; i++) sr[i] <= sr[i-1];
    end
    assign dest_out = sr[DEST_SYNC_FF-1];
endmodule

// Asynchronous assert, synchronous release (active high or low).
module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    input  logic src_arst,
    input  logic dest_clk,
    output logic dest_arst
);
    logic [DEST_SYNC_FF-1:0] sr;
    if (RST_ACTIVE_HIGH != 0) begin : g_hi
        initial sr = '1;
        always_ff @(posedge dest_clk or posedge src_arst) begin
            if (src_arst) sr <= '1;
            else          sr <= {sr[DEST_SYNC_FF-2:0], 1'b0};
        end
    end else begin : g_lo
        initial sr = '0;
        always_ff @(posedge dest_clk or negedge src_arst) begin
            if (!src_arst) sr <= '0;
            else           sr <= {sr[DEST_SYNC_FF-2:0], 1'b1};
        end
    end
    assign dest_arst = sr[DEST_SYNC_FF-1];
endmodule

// Handshake crossing, DEST_EXT_HSK = 0 behaviour: dest_req is one dest_clk pulse with dest_out valid.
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
    logic req_t, ack_t, inflight, rcv_q, req_prev;
    logic [WIDTH-1:0] hold;
    logic [SRC_SYNC_FF-1:0] ack_sr;
    logic [DEST_SYNC_FF-1:0] req_sr;
    logic req_seen;
    initial begin
        req_t = 1'b0; ack_t = 1'b0; inflight = 1'b0; rcv_q = 1'b0; req_prev = 1'b0;
        hold = '0; ack_sr = '0; req_sr = '0; dest_out = '0; dest_req = 1'b0;
    end
    always_ff @(posedge src_clk) begin
        ack_sr <= {ack_sr[SRC_SYNC_FF-2:0], ack_t};
        if (src_send && !inflight && !rcv_q) begin
            req_t <= ~req_t;
            hold <= src_in;
            inflight <= 1'b1;
        end else if (inflight && (ack_sr[SRC_SYNC_FF-1] == req_t)) begin
            inflight <= 1'b0;
            rcv_q <= 1'b1;
        end else if (rcv_q && !src_send) begin
            rcv_q <= 1'b0;
        end
    end
    assign src_rcv = rcv_q;
    assign req_seen = (req_sr[DEST_SYNC_FF-1] != req_prev);
    always_ff @(posedge dest_clk) begin
        req_sr <= {req_sr[DEST_SYNC_FF-2:0], req_t};
        req_prev <= req_sr[DEST_SYNC_FF-1];
        dest_req <= req_seen;
        if (req_seen) dest_out <= hold;
        ack_t <= req_sr[DEST_SYNC_FF-1];
    end
endmodule

module USR_ACCESSE2 (
    output logic [31:0] DATA
);
    assign DATA = 32'h0000_0000;
endmodule

module IBUFDS_GTE4 #(
    parameter logic        REFCLK_EN_TX_PATH = 1'b0,
    parameter logic [1:0]  REFCLK_HROW_CK_SEL = 2'b00,
    parameter logic [1:0]  REFCLK_ICNTL_RX = 2'b00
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
    input  logic [2:0] DIV,
    input  logic       CEMASK,
    input  logic       CLR,
    input  logic       CLRMASK,
    output logic       O
);
    assign O = I;
endmodule

`endif
