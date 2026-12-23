// Simulation-only stand-ins for Xilinx primitives and XPM macros (lint, Icarus elaboration, cocotb).
// Vivado defines SYNTHESIS and uses the real primitives; none of this is seen by synthesis.
`ifndef SYNTHESIS

// Clock buffer: pass-through.
module BUFG (
    input  logic I,
    output logic O
);
    assign O = I;
endmodule

// MMCM: elaboration stand-in only (the cocotb bench drives dp_clk itself).
module MMCME4_ADV #(
    parameter string BANDWIDTH = "OPTIMIZED",
    parameter real   CLKFBOUT_MULT_F = 5.0,
    parameter real   CLKIN1_PERIOD = 0.0,
    parameter real   CLKOUT0_DIVIDE_F = 1.0,
    parameter int    DIVCLK_DIVIDE = 1
) (
    input  logic CLKIN1,
    input  logic CLKFBIN,
    input  logic RST,
    input  logic PWRDWN,
    output logic CLKFBOUT,
    output logic CLKOUT0,
    output logic LOCKED
);
    assign CLKFBOUT = CLKIN1 & ~CLKFBIN & ~RST & ~PWRDWN | CLKIN1;
    assign CLKOUT0  = CLKIN1;
    assign LOCKED   = 1'b1;
endmodule

// Build stamp: 0 in simulation.
module USR_ACCESSE2 (
    output logic [31:0] DATA
);
    assign DATA = 32'd0;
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
    logic [DEST_SYNC_FF-1:0] sh = '0;
    always_ff @(posedge dest_clk) sh <= {sh[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = sh[DEST_SYNC_FF-1];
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
    logic [DEST_SYNC_FF*WIDTH-1:0] sh = '0;
    always_ff @(posedge dest_clk) sh <= {sh[(DEST_SYNC_FF-1)*WIDTH-1:0], src_in};
    assign dest_out = sh[DEST_SYNC_FF*WIDTH-1 -: WIDTH];
endmodule

// Gray-coded bus crossing: in simulation the binary value is passed through the synchroniser stages.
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
    logic [WIDTH-1:0] src_q = '0;
    logic [DEST_SYNC_FF*WIDTH-1:0] sh = '0;
    always_ff @(posedge src_clk) src_q <= src_in_bin;
    always_ff @(posedge dest_clk) sh <= {sh[(DEST_SYNC_FF-1)*WIDTH-1:0], src_q};
    assign dest_out_bin = sh[DEST_SYNC_FF*WIDTH-1 -: WIDTH];
endmodule

// Reset synchroniser (simulation: synchronous shift, active high).
module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    input  logic src_arst,
    input  logic dest_clk,
    output logic dest_arst
);
    logic [DEST_SYNC_FF-1:0] sh = '1;
    always_ff @(posedge dest_clk) sh <= {sh[DEST_SYNC_FF-2:0], src_arst};
    assign dest_arst = sh[DEST_SYNC_FF-1];
endmodule

// Asynchronous FIFO, first-word-fall-through, flags as the real macro (full and empty high in reset).
module xpm_fifo_async #(
    parameter int    CDC_SYNC_STAGES = 2,
    parameter int    FIFO_READ_LATENCY = 0,
    parameter int    FIFO_WRITE_DEPTH = 2048,
    parameter string FIFO_MEMORY_TYPE = "auto",
    parameter int    READ_DATA_WIDTH = 32,
    parameter string READ_MODE = "std",
    parameter string USE_ADV_FEATURES = "0707",
    parameter int    WRITE_DATA_WIDTH = 32,
    parameter int    RELATED_CLOCKS = 0
) (
    input  logic                        sleep,
    input  logic                        rst,
    input  logic                        wr_clk,
    input  logic                        wr_en,
    input  logic [WRITE_DATA_WIDTH-1:0] din,
    output logic                        full,
    input  logic                        rd_clk,
    input  logic                        rd_en,
    output logic [READ_DATA_WIDTH-1:0]  dout,
    output logic                        empty,
    input  logic                        injectsbiterr,
    input  logic                        injectdbiterr
);
    localparam int AW = $clog2(FIFO_WRITE_DEPTH);
    logic [WRITE_DATA_WIDTH-1:0] mem [0:FIFO_WRITE_DEPTH-1];
    logic [AW:0] wptr = '0;
    logic [AW:0] rptr = '0;
    logic [AW:0] wptr_s1 = '0, wptr_s2 = '0;
    logic [AW:0] rptr_s1 = '0, rptr_s2 = '0;
    initial for (int i = 0; i < FIFO_WRITE_DEPTH; i++) mem[i] = '0;

    always_ff @(posedge wr_clk) begin
        rptr_s1 <= rptr;
        rptr_s2 <= rptr_s1;
        if (rst) wptr <= '0;
        else if (wr_en && !full) begin
            mem[wptr[AW-1:0]] <= din;
            wptr <= wptr + 1'b1;
        end
    end
    always_ff @(posedge rd_clk) begin
        wptr_s1 <= wptr;
        wptr_s2 <= wptr_s1;
        if (rst) rptr <= '0;
        else if (rd_en && !empty) rptr <= rptr + 1'b1;
    end
    assign full  = rst | ((wptr - rptr_s2) == (AW+1)'(FIFO_WRITE_DEPTH));
    assign empty = rst | (rptr == wptr_s2);
    assign dout  = mem[rptr[AW-1:0]];
endmodule

`endif
