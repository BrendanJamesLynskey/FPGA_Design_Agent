// Brief 309 item 2: a small asynchronous FIFO (xpm_fifo_async) between two clocks, its memory in block RAM or in distributed RAM.
// MEM = "block" (RAMB18/RAMB36) or "distributed" (LUTRAM). Used out of context with flow/xpm_cdc.tcl; no board pins.
module fifo_top #(parameter string MEM = "block", parameter int W = 32, parameter int DEPTH = 512) (
    input  logic          wr_clk, rd_clk, rst,
    input  logic          wr_en, rd_en,
    input  logic [W-1:0]  din,
    output logic [W-1:0]  dout,
    output logic          full, empty
);
    logic [W-1:0] q;
    xpm_fifo_async #(.FIFO_MEMORY_TYPE(MEM), .FIFO_WRITE_DEPTH(DEPTH), .WRITE_DATA_WIDTH(W), .READ_DATA_WIDTH(W), .READ_MODE("std"),
                     .CDC_SYNC_STAGES(2), .RELATED_CLOCKS(0), .USE_ADV_FEATURES("0000")) u_fifo (
        .rst(rst), .wr_clk(wr_clk), .wr_en(wr_en), .din(din), .full(full), .rd_clk(rd_clk), .rd_en(rd_en), .dout(q), .empty(empty),
        .sleep(1'b0), .injectsbiterr(1'b0), .injectdbiterr(1'b0));
    always_ff @(posedge rd_clk) dout <= q;       // a register behind the memory output, in the read clock
endmodule
