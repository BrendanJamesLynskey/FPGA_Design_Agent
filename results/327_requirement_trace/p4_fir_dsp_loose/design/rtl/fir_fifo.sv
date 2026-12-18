// fir_fifo: 16-bit first-word-fall-through asynchronous FIFO (xpm_fifo_async), 2048 deep.
// The block holds 2048 words so that the 1024-sample limit is enforced by the counters in
// fir_core, never by the FIFO's own full flag (whose usable depth differs between XPM modes).
// rst is synchronous to wr_clk.
module fir_fifo (
    input  logic        wr_clk,
    input  logic        rd_clk,
    input  logic        rst,
    input  logic        wr_en,
    input  logic [15:0] din,
    input  logic        rd_en,
    output logic [15:0] dout,
    output logic        empty,
    output logic        wr_rst_busy,
    output logic        rd_rst_busy
);
    logic        unused_almost_empty, unused_almost_full, unused_data_valid, unused_dbiterr;
    logic        unused_full, unused_overflow, unused_prog_empty, unused_prog_full;
    logic        unused_sbiterr, unused_underflow, unused_wr_ack;
    logic [11:0] unused_rd_data_count, unused_wr_data_count;

    xpm_fifo_async #(
        .CDC_SYNC_STAGES    (2),
        .DOUT_RESET_VALUE   ("0"),
        .ECC_MODE           ("no_ecc"),
        .FIFO_MEMORY_TYPE   ("block"),
        .FIFO_READ_LATENCY  (0),
        .FIFO_WRITE_DEPTH   (2048),
        .FULL_RESET_VALUE   (0),
        .PROG_EMPTY_THRESH  (10),
        .PROG_FULL_THRESH   (10),
        .RD_DATA_COUNT_WIDTH(12),
        .READ_DATA_WIDTH    (16),
        .READ_MODE          ("fwft"),
        .RELATED_CLOCKS     (0),
        .SIM_ASSERT_CHK     (0),
        .USE_ADV_FEATURES   ("0000"),
        .WAKEUP_TIME        (0),
        .WRITE_DATA_WIDTH   (16),
        .WR_DATA_COUNT_WIDTH(12)
    ) u_fifo (
        .almost_empty (unused_almost_empty),
        .almost_full  (unused_almost_full),
        .data_valid   (unused_data_valid),
        .dbiterr      (unused_dbiterr),
        .dout         (dout),
        .empty        (empty),
        .full         (unused_full),
        .overflow     (unused_overflow),
        .prog_empty   (unused_prog_empty),
        .prog_full    (unused_prog_full),
        .rd_data_count(unused_rd_data_count),
        .rd_rst_busy  (rd_rst_busy),
        .sbiterr      (unused_sbiterr),
        .underflow    (unused_underflow),
        .wr_ack       (unused_wr_ack),
        .wr_data_count(unused_wr_data_count),
        .wr_rst_busy  (wr_rst_busy),
        .din          (din),
        .injectdbiterr(1'b0),
        .injectsbiterr(1'b0),
        .rd_clk       (rd_clk),
        .rd_en        (rd_en),
        .rst          (rst),
        .sleep        (1'b0),
        .wr_clk       (wr_clk),
        .wr_en        (wr_en)
    );
endmodule
