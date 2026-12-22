// Simulation-only stand-ins for the Xilinx primitives and XPM macros; Vivado supplies the real ones.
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
    input  logic                src_clk,
    input  logic [WIDTH-1:0]    src_in,
    input  logic                dest_clk,
    output logic [WIDTH-1:0]    dest_out
);
    logic [WIDTH-1:0] sync [0:DEST_SYNC_FF-1];
    always_ff @(posedge dest_clk) begin
        sync[0] <= src_in;
        for (int i = 1; i < DEST_SYNC_FF; i++) sync[i] <= sync[i-1];
    end
    assign dest_out = sync[DEST_SYNC_FF-1];
endmodule

// Handshake bus crossing: src_send held until src_rcv; dest_req pulses one dest clock with dest_out valid.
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
    logic                    req_t = 1'b0;
    logic [WIDTH-1:0]        hold = '0;
    logic [1:0]              st = 2'd0;
    logic [SRC_SYNC_FF-1:0]  ack_s = '0;
    logic                    dack_t = 1'b0;
    logic [DEST_SYNC_FF-1:0] req_s = '0;

    always_ff @(posedge src_clk) begin
        ack_s <= {ack_s[SRC_SYNC_FF-2:0], dack_t};
        case (st)
            2'd0: if (src_send) begin hold <= src_in; req_t <= ~req_t; st <= 2'd1; end
            2'd1: if (ack_s[SRC_SYNC_FF-1] == req_t) begin src_rcv <= 1'b1; st <= 2'd2; end
            2'd2: if (!src_send) begin src_rcv <= 1'b0; st <= 2'd0; end
            default: st <= 2'd0;
        endcase
    end

    always_ff @(posedge dest_clk) begin
        req_s <= {req_s[DEST_SYNC_FF-2:0], req_t};
        dest_req <= 1'b0;
        if (req_s[DEST_SYNC_FF-1] != dack_t) begin
            dack_t   <= req_s[DEST_SYNC_FF-1];
            dest_out <= hold;
            dest_req <= 1'b1;
        end
    end

    initial begin
        src_rcv  = 1'b0;
        dest_req = 1'b0;
        dest_out = '0;
    end
endmodule

module USR_ACCESSE2 (
    output logic        CFGCLK,
    output logic [31:0] DATA,
    output logic        DATAVALID
);
    assign CFGCLK = 1'b0;
    assign DATA = 32'd0;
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
    assign O = I;
    assign ODIV2 = I;
endmodule

module BUFG_GT #(
    parameter int unsigned STARTUP_VALUE = 0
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

`endif
