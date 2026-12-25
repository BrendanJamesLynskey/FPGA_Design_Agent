// Simulation-only stand-ins for the Xilinx primitives and XPM macros the design uses.
// Vivado supplies the real ones in synthesis (SYNTHESIS is defined there).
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
    logic [DEST_SYNC_FF-1:0] sr = '0;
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
    logic [WIDTH-1:0] sr [0:DEST_SYNC_FF-1];
    initial for (int i = 0; i < DEST_SYNC_FF; i++) sr[i] = '0;
    always_ff @(posedge dest_clk) begin
        sr[0] <= src_in;
        for (int i = 1; i < DEST_SYNC_FF; i++) sr[i] <= sr[i-1];
    end
    assign dest_out = sr[DEST_SYNC_FF-1];
endmodule

// Gray-coded counter crossing: the stub is a plain two-stage synchroniser of the binary value.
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
    logic [WIDTH-1:0] s1 = '0;
    logic [WIDTH-1:0] s2 = '0;
    always_ff @(posedge dest_clk) begin
        s1 <= src_in_bin;
        s2 <= s1;
    end
    assign dest_out_bin = s2;
endmodule

// Four-phase level handshake (external destination acknowledge).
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
    logic [WIDTH-1:0] data_q = '0;
    logic             send_q = 1'b0;
    logic             rq1 = 1'b0;
    logic             rq2 = 1'b0;
    logic             ak1 = 1'b0;
    logic             ak2 = 1'b0;
    always_ff @(posedge src_clk) begin
        send_q <= src_send;
        if (src_send) data_q <= src_in;
        ak1 <= dest_ack;
        ak2 <= ak1;
    end
    always_ff @(posedge dest_clk) begin
        rq1 <= send_q;
        rq2 <= rq1;
    end
    assign dest_req = rq2;
    assign dest_out = data_q;
    assign src_rcv  = ak2;
endmodule

// Reset synchroniser: the stub is synchronous (assert and release both on dest_clk).
module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    input  logic dest_clk,
    input  logic src_arst,
    output logic dest_arst
);
    logic [DEST_SYNC_FF-1:0] sr = '1;
    always_ff @(posedge dest_clk) begin
        if (src_arst) sr <= '1;
        else          sr <= {sr[DEST_SYNC_FF-2:0], 1'b0};
    end
    assign dest_arst = sr[DEST_SYNC_FF-1];
endmodule

// Asynchronous FIFO, first-word-fall-through, behavioural (binary pointers, two-stage synchronisers).
module xpm_fifo_async #(
    parameter int    CDC_SYNC_STAGES = 2,
    parameter string FIFO_MEMORY_TYPE = "auto",
    parameter int    FIFO_READ_LATENCY = 0,
    parameter int    FIFO_WRITE_DEPTH = 2048,
    parameter int    READ_DATA_WIDTH = 16,
    parameter string READ_MODE = "fwft",
    parameter string USE_ADV_FEATURES = "0000",
    parameter int    WRITE_DATA_WIDTH = 16,
    parameter int    WR_DATA_COUNT_WIDTH = 12,
    parameter int    RD_DATA_COUNT_WIDTH = 12,
    parameter int    RELATED_CLOCKS = 0,
    parameter int    SIM_ASSERT_CHK = 0
) (
    input  logic                           rst,
    input  logic                           wr_clk,
    input  logic                           wr_en,
    input  logic [WRITE_DATA_WIDTH-1:0]    din,
    output logic                           full,
    output logic                           almost_full,
    output logic                           wr_ack,
    output logic                           overflow,
    output logic                           prog_full,
    output logic [WR_DATA_COUNT_WIDTH-1:0] wr_data_count,
    output logic                           wr_rst_busy,
    input  logic                           rd_clk,
    input  logic                           rd_en,
    output logic [READ_DATA_WIDTH-1:0]     dout,
    output logic                           empty,
    output logic                           almost_empty,
    output logic                           data_valid,
    output logic                           underflow,
    output logic                           prog_empty,
    output logic [RD_DATA_COUNT_WIDTH-1:0] rd_data_count,
    output logic                           rd_rst_busy,
    input  logic                           sleep,
    input  logic                           injectsbiterr,
    input  logic                           injectdbiterr,
    output logic                           sbiterr,
    output logic                           dbiterr
);
    localparam int AW = $clog2(FIFO_WRITE_DEPTH);
    logic [WRITE_DATA_WIDTH-1:0] mem [0:FIFO_WRITE_DEPTH-1];
    logic [AW:0] wptr = '0;
    logic [AW:0] rptr = '0;
    logic [AW:0] wp1 = '0;
    logic [AW:0] wp2 = '0;
    logic [AW:0] rp1 = '0;
    logic [AW:0] rp2 = '0;
    logic rw1 = 1'b0;
    logic rw2 = 1'b0;
    logic rr1 = 1'b0;
    logic rr2 = 1'b0;
    logic [AW:0] wdiff;
    logic [AW:0] rdiff;

    assign wdiff = wptr - rp2;
    assign rdiff = wp2 - rptr;
    assign wr_rst_busy = rst | rw1 | rw2;
    assign rd_rst_busy = rr1 | rr2;
    assign full  = (wdiff == (AW+1)'(FIFO_WRITE_DEPTH));
    assign empty = (rdiff == '0) | rr1 | rr2;
    assign wr_data_count = WR_DATA_COUNT_WIDTH'(wdiff);
    assign rd_data_count = RD_DATA_COUNT_WIDTH'(rdiff);
    assign dout = empty ? '0 : mem[rptr[AW-1:0]];
    assign almost_full = 1'b0;
    assign wr_ack = 1'b0;
    assign overflow = 1'b0;
    assign prog_full = 1'b0;
    assign almost_empty = 1'b0;
    assign data_valid = ~empty;
    assign underflow = 1'b0;
    assign prog_empty = 1'b0;
    assign sbiterr = 1'b0;
    assign dbiterr = 1'b0;

    always_ff @(posedge wr_clk) begin
        rw1 <= rst;
        rw2 <= rw1;
        rp1 <= rptr;
        rp2 <= rp1;
        if (rst) wptr <= '0;
        else if (wr_en && !wr_rst_busy && !full) begin
            mem[wptr[AW-1:0]] <= din;
            wptr <= wptr + 1'b1;
        end
    end

    always_ff @(posedge rd_clk) begin
        rr1 <= rst;
        rr2 <= rr1;
        wp1 <= wptr;
        wp2 <= wp1;
        if (rr1) rptr <= '0;
        else if (rd_en && !empty) rptr <= rptr + 1'b1;
    end
endmodule

module BUFG (
    input  logic I,
    output logic O
);
    assign O = I;
endmodule

// Not simulated as a clock source: the cocotb bench drives clk_dsp itself.
module MMCME4_BASE #(
    parameter string BANDWIDTH = "OPTIMIZED",
    parameter real   CLKFBOUT_MULT_F = 5.0,
    parameter real   CLKFBOUT_PHASE = 0.0,
    parameter real   CLKIN1_PERIOD = 0.0,
    parameter real   CLKOUT0_DIVIDE_F = 1.0,
    parameter real   CLKOUT0_DUTY_CYCLE = 0.5,
    parameter real   CLKOUT0_PHASE = 0.0,
    parameter int    DIVCLK_DIVIDE = 1,
    parameter real   REF_JITTER1 = 0.0,
    parameter string STARTUP_WAIT = "FALSE"
) (
    input  logic CLKIN1,
    input  logic CLKFBIN,
    input  logic PWRDWN,
    input  logic RST,
    output logic CLKFBOUT,
    output logic CLKFBOUTB,
    output logic CLKOUT0,
    output logic CLKOUT0B,
    output logic CLKOUT1,
    output logic CLKOUT1B,
    output logic CLKOUT2,
    output logic CLKOUT2B,
    output logic CLKOUT3,
    output logic CLKOUT3B,
    output logic CLKOUT4,
    output logic CLKOUT5,
    output logic CLKOUT6,
    output logic LOCKED
);
    assign CLKFBOUT  = CLKIN1;
    assign CLKFBOUTB = 1'b0;
    assign CLKOUT0   = CLKIN1;
    assign CLKOUT0B  = 1'b0;
    assign CLKOUT1   = 1'b0;
    assign CLKOUT1B  = 1'b0;
    assign CLKOUT2   = 1'b0;
    assign CLKOUT2B  = 1'b0;
    assign CLKOUT3   = 1'b0;
    assign CLKOUT3B  = 1'b0;
    assign CLKOUT4   = 1'b0;
    assign CLKOUT5   = 1'b0;
    assign CLKOUT6   = 1'b0;
    assign LOCKED    = ~RST;
endmodule

module USR_ACCESSE2 (
    output logic        CFGCLK,
    output logic [31:0] DATA,
    output logic        DATAVALID
);
    assign CFGCLK    = 1'b0;
    assign DATA      = 32'h0;
    assign DATAVALID = 1'b1;
endmodule

`endif
