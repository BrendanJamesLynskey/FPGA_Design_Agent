// Simulation-only stand-ins for the XPM macros and clock primitives (Vivado supplies the real ones in synthesis).
`ifndef SYNTHESIS
module IBUFDS_GTE4 #(
    parameter [0:0] REFCLK_EN_TX_PATH = 1'b0,
    parameter [1:0] REFCLK_HROW_CK_SEL = 2'b00,
    parameter [1:0] REFCLK_ICNTL_RX = 2'b00
) (
    input  logic I,
    input  logic IB,
    input  logic CEB,
    output logic O,
    output logic ODIV2
);
    assign O = I & ~CEB & ~IB;
    assign ODIV2 = O;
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
    logic src_r = 1'b0;
    logic [DEST_SYNC_FF-1:0] sync = '0;
    always_ff @(posedge src_clk) src_r <= src_in;
    wire d = (SRC_INPUT_REG != 0) ? src_r : src_in;
    always_ff @(posedge dest_clk) sync <= {sync[DEST_SYNC_FF-2:0], d};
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
    logic [WIDTH-1:0] src_r = '0;
    logic [WIDTH-1:0] sync [DEST_SYNC_FF];
    initial for (int i = 0; i < DEST_SYNC_FF; i++) sync[i] = '0;
    always_ff @(posedge src_clk) src_r <= src_in;
    wire [WIDTH-1:0] d = (SRC_INPUT_REG != 0) ? src_r : src_in;
    always_ff @(posedge dest_clk) begin
        sync[0] <= d;
        for (int i = 1; i < DEST_SYNC_FF; i++) sync[i] <= sync[i-1];
    end
    assign dest_out = sync[DEST_SYNC_FF-1];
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
    logic [DEST_SYNC_FF-1:0] s2d = '0;
    logic [SRC_SYNC_FF-1:0]  a2s = '0;
    logic [WIDTH-1:0]        dout = '0;
    wire ack = (DEST_EXT_HSK != 0) ? dest_ack : s2d[DEST_SYNC_FF-1];
    always_ff @(posedge dest_clk) begin
        s2d <= {s2d[DEST_SYNC_FF-2:0], src_send};
        if (s2d[DEST_SYNC_FF-2]) dout <= src_in;
    end
    always_ff @(posedge src_clk) a2s <= {a2s[SRC_SYNC_FF-2:0], ack};
    assign dest_req = s2d[DEST_SYNC_FF-1];
    assign dest_out = dout;
    assign src_rcv  = a2s[SRC_SYNC_FF-1];
endmodule
`endif
