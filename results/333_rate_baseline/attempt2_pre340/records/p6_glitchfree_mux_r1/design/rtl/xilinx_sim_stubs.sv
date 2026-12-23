// Simulation-only stand-ins for the Xilinx primitives and XPM macros (Vivado supplies the real ones).
`ifndef SYNTHESIS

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
    logic [DEST_SYNC_FF-1:0] sync_q = '0;
    logic src_q = 1'b0;
    always_ff @(posedge src_clk) src_q <= src_in;
    logic d;
    assign d = (SRC_INPUT_REG != 0) ? src_q : src_in;
    always_ff @(posedge dest_clk) sync_q <= {sync_q[DEST_SYNC_FF-2:0], d};
    assign dest_out = sync_q[DEST_SYNC_FF-1];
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
    logic [WIDTH-1:0] sync_q [DEST_SYNC_FF];
    logic [WIDTH-1:0] src_q = '0;
    initial for (int i = 0; i < DEST_SYNC_FF; i++) sync_q[i] = '0;
    always_ff @(posedge src_clk) src_q <= src_in;
    logic [WIDTH-1:0] d;
    assign d = (SRC_INPUT_REG != 0) ? src_q : src_in;
    always_ff @(posedge dest_clk) begin
        sync_q[0] <= d;
        for (int i = 1; i < DEST_SYNC_FF; i++) sync_q[i] <= sync_q[i-1];
    end
    assign dest_out = sync_q[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF    = 4,
    parameter int INIT_SYNC_FF    = 0,
    parameter int RST_ACTIVE_HIGH = 0,
    parameter int VERSION         = 0
) (
    output logic dest_arst,
    input  logic dest_clk,
    input  logic src_arst
);
    // active-high model: asynchronous assert, synchronous release
    logic [DEST_SYNC_FF-1:0] q = '1;
    always_ff @(posedge dest_clk or posedge src_arst) begin
        if (src_arst) q <= '1;
        else          q <= {q[DEST_SYNC_FF-2:0], 1'b0};
    end
    assign dest_arst = q[DEST_SYNC_FF-1];
endmodule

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
    output logic             dest_req,
    output logic [WIDTH-1:0] dest_out
);
    logic req_t = 1'b0;
    logic ack_t = 1'b0;
    logic busy  = 1'b0;
    logic [WIDTH-1:0] hold = '0;
    logic [DEST_SYNC_FF-1:0] ds = '0;
    logic ds_d = 1'b0;
    logic [SRC_SYNC_FF-1:0] as_q = '0;
    logic ack_seen;
    assign ack_seen = (as_q[SRC_SYNC_FF-1] == req_t);
    always_ff @(posedge src_clk) begin
        as_q <= {as_q[SRC_SYNC_FF-2:0], ack_t};
        if (src_send && !busy) begin
            hold  <= src_in;
            req_t <= ~req_t;
            busy  <= 1'b1;
        end else if (busy && ack_seen && !src_send) begin
            busy <= 1'b0;
        end
    end
    assign src_rcv = busy & ack_seen;
    always_ff @(posedge dest_clk) begin
        ds    <= {ds[DEST_SYNC_FF-2:0], req_t};
        ds_d  <= ds[DEST_SYNC_FF-1];
        ack_t <= ds[DEST_SYNC_FF-1];
    end
    assign dest_req = ds[DEST_SYNC_FF-1] ^ ds_d;
    assign dest_out = hold;
endmodule

module BUFG (
    input  logic I,
    output logic O
);
    assign O = I;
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

module IBUFDS_GTE4 #(
    parameter logic        REFCLK_EN_TX_PATH  = 1'b0,
    parameter logic [1:0]  REFCLK_HROW_CK_SEL = 2'b00,
    parameter logic [1:0]  REFCLK_ICNTL_RX    = 2'b00
) (
    input  logic I,
    input  logic IB,
    input  logic CEB,
    output logic ODIV2
);
    assign ODIV2 = I;
endmodule

// one-clock helper of BUFGCTRL: the enable of an input is captured while that input is low (glitch-free)
module p6_sim_ce_latch #(
    parameter logic INIT = 1'b0
) (
    input  logic clk,
    input  logic en,
    output logic q
);
    logic q_r = INIT;
    always_ff @(negedge clk) q_r <= en;
    assign q = q_r;
endmodule

module BUFGCTRL #(
    parameter int    INIT_OUT      = 0,
    parameter string PRESELECT_I0  = "FALSE",
    parameter string PRESELECT_I1  = "FALSE"
) (
    output logic O,
    input  logic CE0,
    input  logic CE1,
    input  logic I0,
    input  logic I1,
    input  logic IGNORE0,
    input  logic IGNORE1,
    input  logic S0,
    input  logic S1
);
    logic c0, c1;
    p6_sim_ce_latch #(.INIT(PRESELECT_I0 == "TRUE")) u_l0 (.clk(I0), .en(CE0 & S0), .q(c0));
    p6_sim_ce_latch #(.INIT(PRESELECT_I1 == "TRUE")) u_l1 (.clk(I1), .en(CE1 & S1), .q(c1));
    assign O = (I0 & c0) | (I1 & c1);
endmodule

module USR_ACCESSE2 (
    output logic [31:0] DATA
);
    assign DATA = 32'd0;
endmodule

`endif
