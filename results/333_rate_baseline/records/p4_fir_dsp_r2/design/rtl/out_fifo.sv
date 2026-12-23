// out_fifo: 1024 x 16 asynchronous FIFO, written in the clk_dp domain, read in the clk (bus) domain.
// First-word-fall-through. rst is synchronous to wr_clk (clk_dp).
module out_fifo (
    input  logic        wr_clk,
    input  logic        rst,
    input  logic        wr_en,
    input  logic [15:0] din,
    output logic        full,
    output logic        wr_rst_busy,
    input  logic        rd_clk,
    input  logic        rd_en,
    output logic [15:0] dout,
    output logic        empty,
    output logic        rd_rst_busy
);
    xpm_fifo_async #(
        .CDC_SYNC_STAGES   (2),
        .FIFO_MEMORY_TYPE  ("block"),
        .FIFO_READ_LATENCY (0),
        .FIFO_WRITE_DEPTH  (1024),
        .READ_DATA_WIDTH   (16),
        .READ_MODE         ("fwft"),
        .USE_ADV_FEATURES  ("0000"),
        .WRITE_DATA_WIDTH  (16)
    ) u_xpm (
        .sleep       (1'b0),
        .rst         (rst),
        .wr_clk      (wr_clk),
        .wr_en       (wr_en),
        .din         (din),
        .full        (full),
        .wr_rst_busy (wr_rst_busy),
        .rd_clk      (rd_clk),
        .rd_en       (rd_en),
        .dout        (dout),
        .empty       (empty),
        .rd_rst_busy (rd_rst_busy)
    );
endmodule
