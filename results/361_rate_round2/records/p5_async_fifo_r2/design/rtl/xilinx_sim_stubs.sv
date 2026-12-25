// Simulation-only stand-ins for the Xilinx primitives and XPM macros. Vivado supplies the real ones.
`ifndef SYNTHESIS

// xpm_cdc_single: a plain dest_clk shift register (the stand-in does not model the source register).
module xpm_cdc_single #(
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 1,
    parameter int VERSION        = 0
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
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 1,
    parameter int VERSION        = 0,
    parameter int WIDTH          = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out
);
    logic [WIDTH-1:0]                src_q = '0;
    logic [DEST_SYNC_FF*WIDTH-1:0]   sync  = '0;
    logic [WIDTH-1:0]                d;
    always_ff @(posedge src_clk) src_q <= src_in;
    assign d = (SRC_INPUT_REG != 0) ? src_q : src_in;
    always_ff @(posedge dest_clk) sync <= {sync[(DEST_SYNC_FF-1)*WIDTH-1:0], d};
    assign dest_out = sync[DEST_SYNC_FF*WIDTH-1 -: WIDTH];
endmodule

module xpm_cdc_gray #(
    parameter int DEST_SYNC_FF          = 4,
    parameter int INIT_SYNC_FF          = 0,
    parameter int REG_OUTPUT            = 0,
    parameter int SIM_ASSERT_CHK        = 0,
    parameter int SIM_LOSSLESS_GRAY_CHK = 0,
    parameter int VERSION               = 0,
    parameter int WIDTH                 = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in_bin,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out_bin
);
    function automatic logic [WIDTH-1:0] g2b(input logic [WIDTH-1:0] g);
        logic [WIDTH-1:0] b;
        b[WIDTH-1] = g[WIDTH-1];
        for (int i = WIDTH - 2; i >= 0; i--) b[i] = b[i+1] ^ g[i];
        g2b = b;
    endfunction

    logic [WIDTH-1:0]              gray_s = '0;
    logic [DEST_SYNC_FF*WIDTH-1:0] chain  = '0;
    always_ff @(posedge src_clk)  gray_s <= src_in_bin ^ (src_in_bin >> 1);
    always_ff @(posedge dest_clk) chain  <= {chain[(DEST_SYNC_FF-1)*WIDTH-1:0], gray_s};
    assign dest_out_bin = g2b(chain[DEST_SYNC_FF*WIDTH-1 -: WIDTH]);
endmodule

module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF    = 4,
    parameter int INIT_SYNC_FF    = 0,
    parameter int RST_ACTIVE_HIGH = 0,
    parameter int VERSION         = 0
) (
    input  logic dest_clk,
    input  logic src_arst,
    output logic dest_arst
);
    if (RST_ACTIVE_HIGH != 0) begin : g_hi
        logic [DEST_SYNC_FF-1:0] chain = '1;
        always_ff @(posedge dest_clk or posedge src_arst) begin
            if (src_arst) chain <= '1;
            else          chain <= {chain[DEST_SYNC_FF-2:0], 1'b0};
        end
        assign dest_arst = chain[DEST_SYNC_FF-1];
    end else begin : g_lo
        logic [DEST_SYNC_FF-1:0] chain = '0;
        always_ff @(posedge dest_clk or negedge src_arst) begin
            if (!src_arst) chain <= '0;
            else           chain <= {chain[DEST_SYNC_FF-2:0], 1'b1};
        end
        assign dest_arst = chain[DEST_SYNC_FF-1];
    end
endmodule

// Handshake model for DEST_EXT_HSK = 0: dest_req is one dest_clk pulse with dest_out valid;
// src_rcv rises when the destination has taken the data and falls after src_send falls.
module xpm_cdc_handshake #(
    parameter int DEST_EXT_HSK   = 1,
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_SYNC_FF    = 4,
    parameter int VERSION        = 0,
    parameter int WIDTH          = 1
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             src_send,
    output logic             src_rcv,
    input  logic             dest_clk,
    input  logic             dest_ack,
    output logic [WIDTH-1:0] dest_out,
    output logic             dest_req
);
    logic                    req_t     = 1'b0;
    logic                    send_q    = 1'b0;
    logic [WIDTH-1:0]        data_q    = '0;
    logic [DEST_SYNC_FF-1:0] req_sync  = '0;
    logic                    dest_seen = 1'b0;
    logic                    ack_t     = 1'b0;
    logic [SRC_SYNC_FF-1:0]  ack_sync  = '0;
    logic                    got;

    always_ff @(posedge src_clk) begin
        send_q <= src_send;
        if (src_send && !send_q) begin
            req_t  <= ~req_t;
            data_q <= src_in;
        end
        ack_sync <= {ack_sync[SRC_SYNC_FF-2:0], ack_t};
    end

    assign got = (req_sync[DEST_SYNC_FF-1] != dest_seen);

    initial begin
        dest_out = '0;
        dest_req = 1'b0;
    end

    always_ff @(posedge dest_clk) begin
        req_sync  <= {req_sync[DEST_SYNC_FF-2:0], req_t};
        dest_seen <= req_sync[DEST_SYNC_FF-1];
        dest_req  <= got;
        if (got) begin
            dest_out <= data_q;
            ack_t    <= req_sync[DEST_SYNC_FF-1];
        end
    end

    assign src_rcv = send_q & (ack_sync[SRC_SYNC_FF-1] == req_t);
endmodule

// USR_ACCESSE2: ports used by the design only; the bitstream stamp reads 0 in simulation.
module USR_ACCESSE2 (
    output logic [31:0] DATA,
    output logic        DATAVALID
);
    assign DATA      = 32'h0;
    assign DATAVALID = 1'b1;
endmodule

// IBUFDS_GTE4: ports used by the design only (O is not used, only ODIV2).
module IBUFDS_GTE4 #(
    parameter logic       REFCLK_EN_TX_PATH  = 1'b0,
    parameter logic [1:0] REFCLK_HROW_CK_SEL = 2'b00,
    parameter logic [1:0] REFCLK_ICNTL_RX    = 2'b00
) (
    input  logic CEB,
    input  logic I,
    input  logic IB,
    output logic ODIV2
);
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
