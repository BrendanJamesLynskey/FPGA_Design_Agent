// Simulation-only stand-ins for Xilinx primitives and XPM macros (Vivado supplies the real ones in synthesis).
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
    logic [DEST_SYNC_FF-1:0] sync_q = '0;
    always_ff @(posedge dest_clk) sync_q <= {sync_q[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = sync_q[DEST_SYNC_FF-1];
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
    logic [DEST_SYNC_FF*WIDTH-1:0] sync_q = '0;
    always_ff @(posedge dest_clk) sync_q <= {sync_q[(DEST_SYNC_FF-1)*WIDTH-1:0], src_in};
    assign dest_out = sync_q[DEST_SYNC_FF*WIDTH-1 -: WIDTH];
endmodule

// Gray-coded counter crossing: the source binary value is Gray-coded in a register, passes DEST_SYNC_FF stages
// in the destination clock, and is decoded back to binary.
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
    logic [WIDTH-1:0] src_gray = '0;
    logic [DEST_SYNC_FF*WIDTH-1:0] sync_q = '0;
    logic [WIDTH-1:0] last;
    logic [WIDTH-1:0] bin;
    always_ff @(posedge src_clk) src_gray <= src_in_bin ^ (src_in_bin >> 1);
    always_ff @(posedge dest_clk) sync_q <= {sync_q[(DEST_SYNC_FF-1)*WIDTH-1:0], src_gray};
    assign last = sync_q[DEST_SYNC_FF*WIDTH-1 -: WIDTH];
    always_comb begin
        bin[WIDTH-1] = last[WIDTH-1];
        for (int i = WIDTH - 2; i >= 0; i--) bin[i] = bin[i+1] ^ last[i];
    end
    assign dest_out_bin = bin;
endmodule

// Behavioural asynchronous FIFO, first-word-fall-through, Gray pointers with two-flop synchronisers.
// Reset (synchronous to wr_clk) clears both domains; busy flags stretch past the reset.
module xpm_fifo_async #(
    parameter int CDC_SYNC_STAGES = 2,
    parameter FIFO_MEMORY_TYPE = "auto",
    parameter int FIFO_READ_LATENCY = 0,
    parameter int FIFO_WRITE_DEPTH = 2048,
    parameter int READ_DATA_WIDTH = 16,
    parameter READ_MODE = "fwft",
    parameter int RELATED_CLOCKS = 0,
    parameter USE_ADV_FEATURES = "0000",
    parameter int WRITE_DATA_WIDTH = 16
) (
    input  logic                         rst,
    input  logic                         wr_clk,
    input  logic                         wr_en,
    input  logic [WRITE_DATA_WIDTH-1:0]  din,
    input  logic                         rd_clk,
    input  logic                         rd_en,
    output logic [READ_DATA_WIDTH-1:0]   dout,
    output logic                         empty,
    output logic                         wr_rst_busy,
    output logic                         rd_rst_busy,
    input  logic                         sleep,
    input  logic                         injectsbiterr,
    input  logic                         injectdbiterr
);
    localparam int AW = $clog2(FIFO_WRITE_DEPTH);
    logic [WRITE_DATA_WIDTH-1:0] mem [0:FIFO_WRITE_DEPTH-1];
    logic [AW:0] wptr = '0;
    logic [AW:0] rptr = '0;
    logic [AW:0] rg_s1 = '0;
    logic [AW:0] rg_s2 = '0;
    logic [AW:0] wg_s1 = '0;
    logic [AW:0] wg_s2 = '0;
    logic        wr_q1 = 1'b0;
    logic        rr1 = 1'b0;
    logic        rr2 = 1'b0;
    logic        rr3 = 1'b0;
    logic [AW:0] wgray;
    logic [AW:0] rgray;
    logic [AW:0] rbin_w;
    logic [AW:0] wbin_r;
    logic        full_i;

    initial begin
        for (int i = 0; i < FIFO_WRITE_DEPTH; i++) mem[i] = '0;
    end

    assign wgray = wptr ^ (wptr >> 1);
    assign rgray = rptr ^ (rptr >> 1);
    assign wr_rst_busy = rst | wr_q1;
    assign rd_rst_busy = rr1 | rr2 | rr3;

    always_comb begin
        rbin_w[AW] = rg_s2[AW];
        for (int i = AW - 1; i >= 0; i--) rbin_w[i] = rbin_w[i+1] ^ rg_s2[i];
        wbin_r[AW] = wg_s2[AW];
        for (int i = AW - 1; i >= 0; i--) wbin_r[i] = wbin_r[i+1] ^ wg_s2[i];
    end
    assign full_i = ((wptr - rbin_w) == (AW + 1)'(FIFO_WRITE_DEPTH));
    assign empty = (rptr == wbin_r);
    assign dout = mem[rptr[AW-1:0]];

    always_ff @(posedge wr_clk) begin
        wr_q1 <= rst;
        if (rst) begin
            wptr <= '0;
            rg_s1 <= '0;
            rg_s2 <= '0;
        end else begin
            rg_s1 <= rgray;
            rg_s2 <= rg_s1;
            if (wr_en && !full_i && !wr_rst_busy) begin
                mem[wptr[AW-1:0]] <= din;
                wptr <= wptr + 1'b1;
            end
        end
    end

    always_ff @(posedge rd_clk) begin
        rr1 <= rst;
        rr2 <= rr1;
        rr3 <= rr2;
        if (rr2) begin
            rptr <= '0;
            wg_s1 <= '0;
            wg_s2 <= '0;
        end else begin
            wg_s1 <= wgray;
            wg_s2 <= wg_s1;
            if (rd_en && !empty && !rd_rst_busy) rptr <= rptr + 1'b1;
        end
    end
endmodule

// Build stamp word: 0 in simulation.
module USR_ACCESSE2 (
    output logic [31:0] DATA
);
    assign DATA = 32'h0;
endmodule

module BUFG (
    input  logic I,
    output logic O
);
    assign O = I;
endmodule

// Not a real clock multiplier: elaboration stand-in only (the bench drives clk_dp itself).
module MMCME4_BASE #(
    parameter BANDWIDTH = "OPTIMIZED",
    parameter real CLKFBOUT_MULT_F = 5.0,
    parameter real CLKFBOUT_PHASE = 0.0,
    parameter real CLKIN1_PERIOD = 0.0,
    parameter real CLKOUT0_DIVIDE_F = 1.0,
    parameter real CLKOUT0_DUTY_CYCLE = 0.5,
    parameter real CLKOUT0_PHASE = 0.0,
    parameter int DIVCLK_DIVIDE = 1,
    parameter real REF_JITTER1 = 0.0,
    parameter STARTUP_WAIT = "FALSE"
) (
    input  logic CLKIN1,
    input  logic CLKFBIN,
    output logic CLKFBOUT,
    output logic CLKOUT0,
    input  logic PWRDWN,
    input  logic RST
);
    assign CLKFBOUT = CLKIN1;
    assign CLKOUT0 = CLKIN1;
endmodule

`endif
