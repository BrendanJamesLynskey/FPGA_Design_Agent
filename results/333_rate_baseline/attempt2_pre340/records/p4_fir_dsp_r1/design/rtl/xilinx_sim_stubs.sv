// Simulation-only stand-ins for the Xilinx primitives and XPM macros used by the design.
// Vivado supplies the real ones in synthesis (SYNTHESIS is defined there, so none of this is compiled).
`ifndef SYNTHESIS

module xpm_cdc_single #(
    parameter integer DEST_SYNC_FF = 4,
    parameter integer INIT_SYNC_FF = 0,
    parameter integer SIM_ASSERT_CHK = 0,
    parameter integer SRC_INPUT_REG = 1
) (
    input  logic src_clk,
    input  logic src_in,
    input  logic dest_clk,
    output logic dest_out
);
    // the source register of the real macro is not modelled (levels only, no timing in simulation)
    logic [DEST_SYNC_FF-1:0] sync_q = '0;
    always_ff @(posedge dest_clk) sync_q <= {sync_q[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = sync_q[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_array_single #(
    parameter integer DEST_SYNC_FF = 4,
    parameter integer INIT_SYNC_FF = 0,
    parameter integer SIM_ASSERT_CHK = 0,
    parameter integer SRC_INPUT_REG = 1,
    parameter integer WIDTH = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out
);
    logic [WIDTH-1:0] s0 = '0;
    logic [WIDTH-1:0] s1 = '0;
    logic [WIDTH-1:0] s2 = '0;
    logic [WIDTH-1:0] s3 = '0;
    always_ff @(posedge dest_clk) begin
        s0 <= src_in;
        s1 <= s0;
        s2 <= s1;
        s3 <= s2;
    end
    assign dest_out = (DEST_SYNC_FF <= 2) ? s1 : ((DEST_SYNC_FF == 3) ? s2 : s3);
endmodule

module xpm_cdc_async_rst #(
    parameter integer DEST_SYNC_FF = 4,
    parameter integer INIT_SYNC_FF = 0,
    parameter integer RST_ACTIVE_HIGH = 0
) (
    input  logic src_arst,
    input  logic dest_clk,
    output logic dest_arst
);
    // asynchronous assert, synchronous release (active-high form only)
    logic [DEST_SYNC_FF-1:0] s = '1;
    always_ff @(posedge dest_clk or posedge src_arst) begin
        if (src_arst) s <= '1;
        else          s <= {s[DEST_SYNC_FF-2:0], 1'b0};
    end
    assign dest_arst = s[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_handshake #(
    parameter integer DEST_EXT_HSK = 1,
    parameter integer DEST_SYNC_FF = 4,
    parameter integer INIT_SYNC_FF = 0,
    parameter integer SIM_ASSERT_CHK = 0,
    parameter integer SRC_SYNC_FF = 4,
    parameter integer WIDTH = 1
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
    logic [WIDTH-1:0]        data_ff = '0;
    logic                    req_tog = 1'b0;
    logic                    ack_tog = 1'b0;
    logic                    pend = 1'b0;
    logic                    rcv_r = 1'b0;
    logic [SRC_SYNC_FF-1:0]  ack_s = '0;
    logic [DEST_SYNC_FF-1:0] req_s = '0;
    logic                    req_pend;

    always_ff @(posedge src_clk) begin
        ack_s <= {ack_s[SRC_SYNC_FF-2:0], ack_tog};
        if (src_send && !pend && !rcv_r) begin
            data_ff <= src_in;
            req_tog <= ~req_tog;
            pend    <= 1'b1;
        end else if (pend && (ack_s[SRC_SYNC_FF-1] == req_tog)) begin
            pend  <= 1'b0;
            rcv_r <= 1'b1;
        end else if (rcv_r && !src_send) begin
            rcv_r <= 1'b0;
        end
    end
    assign src_rcv = rcv_r;

    assign req_pend = (req_s[DEST_SYNC_FF-1] != ack_tog);
    always_ff @(posedge dest_clk) begin
        req_s <= {req_s[DEST_SYNC_FF-2:0], req_tog};
        if (req_pend && ((DEST_EXT_HSK == 0) || dest_ack)) ack_tog <= req_s[DEST_SYNC_FF-1];
    end
    assign dest_req = req_pend;
    assign dest_out = data_ff;
endmodule

// First-word-fall-through asynchronous FIFO model (READ_MODE "fwft" only), 0 reset latency.
module xpm_fifo_async #(
    parameter integer CDC_SYNC_STAGES = 2,
    parameter         DOUT_RESET_VALUE = "0",
    parameter         ECC_MODE = "no_ecc",
    parameter         FIFO_MEMORY_TYPE = "auto",
    parameter integer FIFO_READ_LATENCY = 1,
    parameter integer FIFO_WRITE_DEPTH = 2048,
    parameter integer FULL_RESET_VALUE = 0,
    parameter integer PROG_EMPTY_THRESH = 10,
    parameter integer PROG_FULL_THRESH = 10,
    parameter integer RD_DATA_COUNT_WIDTH = 1,
    parameter integer READ_DATA_WIDTH = 16,
    parameter         READ_MODE = "std",
    parameter integer RELATED_CLOCKS = 0,
    parameter integer SIM_ASSERT_CHK = 0,
    parameter         USE_ADV_FEATURES = "0707",
    parameter integer WAKEUP_TIME = 0,
    parameter integer WRITE_DATA_WIDTH = 16,
    parameter integer WR_DATA_COUNT_WIDTH = 1
) (
    output logic                           almost_empty,
    output logic                           almost_full,
    output logic                           data_valid,
    output logic                           dbiterr,
    output logic [READ_DATA_WIDTH-1:0]     dout,
    output logic                           empty,
    output logic                           full,
    output logic                           overflow,
    output logic                           prog_empty,
    output logic                           prog_full,
    output logic [RD_DATA_COUNT_WIDTH-1:0] rd_data_count,
    output logic                           rd_rst_busy,
    output logic                           sbiterr,
    output logic                           underflow,
    output logic                           wr_ack,
    output logic [WR_DATA_COUNT_WIDTH-1:0] wr_data_count,
    output logic                           wr_rst_busy,
    input  logic [WRITE_DATA_WIDTH-1:0]    din,
    input  logic                           injectdbiterr,
    input  logic                           injectsbiterr,
    input  logic                           rd_clk,
    input  logic                           rd_en,
    input  logic                           rst,
    input  logic                           sleep,
    input  logic                           wr_clk,
    input  logic                           wr_en
);
    localparam integer AW = $clog2(FIFO_WRITE_DEPTH);
    logic [WRITE_DATA_WIDTH-1:0] mem [0:FIFO_WRITE_DEPTH-1];
    logic [AW:0] wptr = '0;
    logic [AW:0] rptr = '0;
    logic [AW:0] wptr_s1 = '0;
    logic [AW:0] wptr_s2 = '0;
    logic [AW:0] rptr_s1 = '0;
    logic [AW:0] rptr_s2 = '0;
    logic [AW:0] wcnt;
    logic [AW:0] rcnt;

    initial begin
        for (int i = 0; i < FIFO_WRITE_DEPTH; i++) mem[i] = '0;
    end

    assign wcnt = wptr - rptr_s2;
    assign rcnt = wptr_s2 - rptr;
    assign full  = wcnt[AW];
    assign empty = (rcnt == '0);

    always_ff @(posedge wr_clk or posedge rst) begin
        if (rst) begin
            wptr    <= '0;
            rptr_s1 <= '0;
            rptr_s2 <= '0;
        end else begin
            rptr_s1 <= rptr;
            rptr_s2 <= rptr_s1;
            if (wr_en && !full) begin
                mem[wptr[AW-1:0]] <= din;
                wptr <= wptr + 1'b1;
            end
        end
    end

    always_ff @(posedge rd_clk or posedge rst) begin
        if (rst) begin
            rptr    <= '0;
            wptr_s1 <= '0;
            wptr_s2 <= '0;
        end else begin
            wptr_s1 <= wptr;
            wptr_s2 <= wptr_s1;
            if (rd_en && !empty) rptr <= rptr + 1'b1;
        end
    end

    assign dout          = mem[rptr[AW-1:0]];
    assign wr_data_count = wcnt[WR_DATA_COUNT_WIDTH-1:0];
    assign rd_data_count = rcnt[RD_DATA_COUNT_WIDTH-1:0];
    assign data_valid    = !empty;
    assign almost_empty  = 1'b0;
    assign almost_full   = 1'b0;
    assign dbiterr       = 1'b0;
    assign sbiterr       = 1'b0;
    assign overflow      = 1'b0;
    assign underflow     = 1'b0;
    assign prog_empty    = 1'b0;
    assign prog_full     = 1'b0;
    assign wr_ack        = 1'b0;
    assign rd_rst_busy   = 1'b0;
    assign wr_rst_busy   = 1'b0;
endmodule

module MMCME4_BASE #(
    parameter         BANDWIDTH = "OPTIMIZED",
    parameter real    CLKFBOUT_MULT_F = 5.0,
    parameter real    CLKIN1_PERIOD = 0.0,
    parameter real    CLKOUT0_DIVIDE_F = 1.0,
    parameter integer DIVCLK_DIVIDE = 1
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
    assign LOCKED   = ~RST & ~PWRDWN;
endmodule

module BUFG (
    input  logic I,
    output logic O
);
    assign O = I;
endmodule

`endif
