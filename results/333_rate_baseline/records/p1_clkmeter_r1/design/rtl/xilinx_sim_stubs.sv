// Simulation-only stand-ins for Xilinx primitives and XPM macros. Vivado supplies the real ones in synthesis.
`ifndef SYNTHESIS

module xpm_cdc_single #(
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 1
) (
    input  logic src_clk,
    input  logic src_in,
    input  logic dest_clk,
    output logic dest_out
);
    logic [7:0] chain = 8'd0;
    always_ff @(posedge dest_clk) chain <= {chain[6:0], src_in};
    assign dest_out = chain[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 1,
    parameter int WIDTH          = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out
);
    logic [WIDTH-1:0] c0 = '0, c1 = '0, c2 = '0, c3 = '0;
    always_ff @(posedge dest_clk) begin c0 <= src_in; c1 <= c0; c2 <= c1; c3 <= c2; end
    assign dest_out = (DEST_SYNC_FF <= 2) ? c1 : (DEST_SYNC_FF == 3) ? c2 : c3;
endmodule

module xpm_cdc_handshake #(
    parameter int DEST_EXT_HSK   = 1,
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_SYNC_FF    = 4,
    parameter int WIDTH          = 1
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
    logic [WIDTH-1:0] data = '0;
    logic req_t = 1'b0, pend = 1'b0, rcv_r = 1'b0;
    logic [2:0] ack_s = 3'd0;
    logic [2:0] req_s = 3'd0;
    logic ack_t = 1'b0, last_req = 1'b0, req_pulse = 1'b0;
    logic [WIDTH-1:0] dout_r = '0;
    always_ff @(posedge src_clk) begin
        ack_s <= {ack_s[1:0], ack_t};
        if (src_send && !rcv_r && !pend) begin data <= src_in; req_t <= ~req_t; pend <= 1'b1; end
        if (pend && (ack_s[2] == req_t)) begin pend <= 1'b0; rcv_r <= 1'b1; end
        if (!src_send) rcv_r <= 1'b0;
    end
    always_ff @(posedge dest_clk) begin
        req_s <= {req_s[1:0], req_t};
        req_pulse <= 1'b0;
        if (req_s[2] != last_req) begin
            last_req <= req_s[2]; dout_r <= data; req_pulse <= 1'b1; ack_t <= req_s[2];
        end
    end
    assign src_rcv  = rcv_r;
    assign dest_out = dout_r;
    assign dest_req = req_pulse;
    wire unused_ack = dest_ack;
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
    parameter logic [0:0] REFCLK_EN_TX_PATH  = 1'b0,
    parameter logic [1:0] REFCLK_HROW_CK_SEL = 2'b00,
    parameter logic [1:0] REFCLK_ICNTL_RX    = 2'b00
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
