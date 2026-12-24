// Simulation-only stand-ins for the Xilinx primitives and XPM macros this design uses.
// Vivado defines SYNTHESIS and supplies the real ones; nothing here reaches synthesis.
`ifndef SYNTHESIS

// ---------------------------------------------------------------- xpm_cdc_single
// (stand-in: the source-side register is left out; only the destination chain is modelled)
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
    logic [DEST_SYNC_FF-1:0] sync;
    initial sync = '0;
    always_ff @(posedge dest_clk) sync <= {sync[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = sync[DEST_SYNC_FF-1];
endmodule

// ---------------------------------------------------------------- xpm_cdc_array_single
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
    logic [WIDTH-1:0] sync [DEST_SYNC_FF];
    initial begin
        for (int i = 0; i < DEST_SYNC_FF; i++) sync[i] = '0;
    end
    always_ff @(posedge dest_clk) begin
        sync[0] <= src_in;
        for (int i = 1; i < DEST_SYNC_FF; i++) sync[i] <= sync[i-1];
    end
    assign dest_out = sync[DEST_SYNC_FF-1];
endmodule

// ---------------------------------------------------------------- xpm_cdc_async_rst
module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    input  logic dest_clk,
    input  logic src_arst,
    output logic dest_arst
);
    logic [DEST_SYNC_FF-1:0] ff;
    wire act = (RST_ACTIVE_HIGH != 0) ? src_arst : ~src_arst;
    initial ff = '1;
    always_ff @(posedge dest_clk or posedge act) begin
        if (act) ff <= '1;
        else     ff <= {ff[DEST_SYNC_FF-2:0], 1'b0};
    end
    assign dest_arst = (RST_ACTIVE_HIGH != 0) ? ff[DEST_SYNC_FF-1] : ~ff[DEST_SYNC_FF-1];
endmodule

// ---------------------------------------------------------------- xpm_cdc_handshake
// Request/acknowledge transfer of WIDTH bits (DEST_EXT_HSK = 0: dest_req is a one-clock pulse).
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
    logic [WIDTH-1:0] data;
    logic req_tgl, busy, rcv;
    logic [DEST_SYNC_FF-1:0] req_s;
    logic [SRC_SYNC_FF-1:0]  ack_s;
    logic ack_tgl;
    initial begin
        data = '0; req_tgl = 1'b0; busy = 1'b0; rcv = 1'b0; req_s = '0; ack_s = '0; ack_tgl = 1'b0;
        dest_req = 1'b0;
    end
    always_ff @(posedge src_clk) begin
        ack_s <= {ack_s[SRC_SYNC_FF-2:0], ack_tgl};
        if (busy) begin
            if (ack_s[SRC_SYNC_FF-1] == req_tgl) begin busy <= 1'b0; rcv <= 1'b1; end
        end else if (rcv) begin
            if (!src_send) rcv <= 1'b0;
        end else if (src_send) begin
            data <= src_in; req_tgl <= ~req_tgl; busy <= 1'b1;
        end
    end
    assign src_rcv = rcv;
    always_ff @(posedge dest_clk) begin
        req_s <= {req_s[DEST_SYNC_FF-2:0], req_tgl};
        dest_req <= 1'b0;
        if (req_s[DEST_SYNC_FF-1] != ack_tgl) begin
            ack_tgl <= req_s[DEST_SYNC_FF-1];
            dest_req <= 1'b1;
        end
    end
    assign dest_out = data;
endmodule

// ---------------------------------------------------------------- xpm_fifo_async (first-word-fall-through only)
module xpm_fifo_async #(
    parameter int CDC_SYNC_STAGES = 2,
    parameter string DOUT_RESET_VALUE = "0",
    parameter string ECC_MODE = "no_ecc",
    parameter string FIFO_MEMORY_TYPE = "auto",
    parameter int FIFO_READ_LATENCY = 1,
    parameter int FIFO_WRITE_DEPTH = 2048,
    parameter int FULL_RESET_VALUE = 0,
    parameter int PROG_EMPTY_THRESH = 10,
    parameter int PROG_FULL_THRESH = 10,
    parameter int RD_DATA_COUNT_WIDTH = 1,
    parameter int READ_DATA_WIDTH = 32,
    parameter string READ_MODE = "std",
    parameter int RELATED_CLOCKS = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter string USE_ADV_FEATURES = "0707",
    parameter int WAKEUP_TIME = 0,
    parameter int WRITE_DATA_WIDTH = 32,
    parameter int WR_DATA_COUNT_WIDTH = 1
) (
    input  logic                        rst,
    input  logic                        sleep,
    input  logic                        injectsbiterr,
    input  logic                        injectdbiterr,
    input  logic                        wr_clk,
    input  logic                        wr_en,
    input  logic [WRITE_DATA_WIDTH-1:0] din,
    output logic                        full,
    output logic                        wr_rst_busy,
    input  logic                        rd_clk,
    input  logic                        rd_en,
    output logic [READ_DATA_WIDTH-1:0]  dout,
    output logic                        empty,
    output logic                        rd_rst_busy
);
    localparam int AW = $clog2(FIFO_WRITE_DEPTH);
    localparam int RB = 2;  // clocks of reset-busy after reset (stand-in value)
    logic [WRITE_DATA_WIDTH-1:0] mem [FIFO_WRITE_DEPTH];
    logic [AW:0] wptr, rptr, wptr_s1, wptr_s2, rptr_s1, rptr_s2;
    logic [3:0]  wcnt, rcnt;
    logic        rst_r1, rst_r2;
    initial begin
        wptr = '0; rptr = '0; wptr_s1 = '0; wptr_s2 = '0; rptr_s1 = '0; rptr_s2 = '0;
        wcnt = '0; rcnt = '0; rst_r1 = 1'b0; rst_r2 = 1'b0;
        for (int i = 0; i < FIFO_WRITE_DEPTH; i++) mem[i] = '0;
    end
    assign full        = ((wptr - rptr_s2) == (AW + 1)'(FIFO_WRITE_DEPTH));
    assign wr_rst_busy = rst || (wcnt != 4'd0);
    always_ff @(posedge wr_clk) begin
        if (rst) begin
            wptr <= '0; rptr_s1 <= '0; rptr_s2 <= '0; wcnt <= 4'(RB);
        end else begin
            if (wcnt != 4'd0) wcnt <= wcnt - 4'd1;
            rptr_s1 <= rptr; rptr_s2 <= rptr_s1;
            if (wr_en && !full && (wcnt == 4'd0)) begin
                mem[wptr[AW-1:0]] <= din;
                wptr <= wptr + 1'b1;
            end
        end
    end
    always_ff @(posedge rd_clk) begin
        rst_r1 <= rst; rst_r2 <= rst_r1;
        if (rst_r2) begin
            rptr <= '0; wptr_s1 <= '0; wptr_s2 <= '0; rcnt <= 4'(RB);
        end else begin
            if (rcnt != 4'd0) rcnt <= rcnt - 4'd1;
            wptr_s1 <= wptr; wptr_s2 <= wptr_s1;
            if (rd_en && !empty && (rcnt == 4'd0)) rptr <= rptr + 1'b1;
        end
    end
    assign empty       = (rptr == wptr_s2) || rst_r2 || (rcnt != 4'd0);
    assign rd_rst_busy = rst_r2 || (rcnt != 4'd0);
    assign dout        = mem[rptr[AW-1:0]];
endmodule

// ---------------------------------------------------------------- device primitives
module USR_ACCESSE2 (
    output logic [31:0] DATA,
    output logic        DATAVALID
);
    assign DATA = 32'h0;
    assign DATAVALID = 1'b1;
endmodule

module BUFG (
    input  logic I,
    output logic O
);
    assign O = I;
endmodule

module MMCME4_BASE #(
    parameter string BANDWIDTH = "OPTIMIZED",
    parameter real CLKFBOUT_MULT_F = 5.0,
    parameter real CLKFBOUT_PHASE = 0.0,
    parameter real CLKIN1_PERIOD = 0.0,
    parameter real CLKOUT0_DIVIDE_F = 1.0,
    parameter int DIVCLK_DIVIDE = 1,
    parameter string STARTUP_WAIT = "FALSE"
) (
    input  logic CLKIN1,
    input  logic CLKFBIN,
    input  logic PWRDWN,
    input  logic RST,
    output logic CLKFBOUT,
    output logic CLKOUT0,
    output logic LOCKED
);
    assign CLKFBOUT = CLKIN1;
    assign CLKOUT0  = CLKIN1;
    assign LOCKED   = ~RST && ~PWRDWN && CLKFBIN;
endmodule

`endif
