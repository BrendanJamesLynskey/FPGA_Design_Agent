// in_fifo: input sample FIFO, asynchronous (write clk_25, read clk_dp), first-word-fall-through,
// 1024 x 16 in block RAM.  rst is synchronous to wr_clk.
module in_fifo #(
    parameter int DEPTH = 1024,
    parameter int WIDTH = 16,
    parameter int CNTW  = 11
) (
    input  logic             rst,
    input  logic             wr_clk,
    input  logic             wr_en,
    input  logic [WIDTH-1:0] din,
    output logic             full,
    output logic             wr_rst_busy,
    input  logic             rd_clk,
    input  logic             rd_en,
    output logic [WIDTH-1:0] dout,
    output logic             empty,
    output logic             rd_rst_busy
);
    xpm_fifo_async #(.CDC_SYNC_STAGES(2), .DOUT_RESET_VALUE("0"), .ECC_MODE("no_ecc"),
                     .FIFO_MEMORY_TYPE("block"), .FIFO_READ_LATENCY(0), .FIFO_WRITE_DEPTH(DEPTH),
                     .FULL_RESET_VALUE(0), .PROG_EMPTY_THRESH(10), .PROG_FULL_THRESH(10),
                     .RD_DATA_COUNT_WIDTH(CNTW), .READ_DATA_WIDTH(WIDTH), .READ_MODE("fwft"),
                     .RELATED_CLOCKS(0), .SIM_ASSERT_CHK(1), .USE_ADV_FEATURES("0000"), .WAKEUP_TIME(0),
                     .WRITE_DATA_WIDTH(WIDTH), .WR_DATA_COUNT_WIDTH(CNTW)) u_fifo (
        .rst(rst), .sleep(1'b0), .injectsbiterr(1'b0), .injectdbiterr(1'b0),
        .wr_clk(wr_clk), .wr_en(wr_en), .din(din), .full(full), .wr_rst_busy(wr_rst_busy),
        .rd_clk(rd_clk), .rd_en(rd_en), .dout(dout), .empty(empty), .rd_rst_busy(rd_rst_busy));
endmodule
