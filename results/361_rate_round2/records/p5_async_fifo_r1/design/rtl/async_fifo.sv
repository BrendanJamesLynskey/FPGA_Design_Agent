// async_fifo: dual-clock storage and the two gray-coded pointer crossings of the FIFO.
// The pointers themselves live in the writer and the reader; this module holds the RAM and the
// synchronisers (xpm_cdc_gray): wptr -> rclk and rptr -> wclk. Empty / full are decided by the users
// from the synchronised pointer and their own pointer.
module async_fifo #(
    parameter int FIFO_DEPTH = 512,
    parameter int DATA_WIDTH = 32
) (
    input  logic                           wclk,
    input  logic                           we,
    input  logic [$clog2(FIFO_DEPTH)-1:0]  waddr,
    input  logic [DATA_WIDTH-1:0]          wdata,
    input  logic [$clog2(FIFO_DEPTH):0]    wptr,     // from a register in wclk
    output logic [$clog2(FIFO_DEPTH):0]    rptr_s,   // read pointer seen in wclk
    input  logic                           rclk,
    input  logic [$clog2(FIFO_DEPTH)-1:0]  raddr,
    output logic [DATA_WIDTH-1:0]          rdata,    // one rclk after raddr
    input  logic [$clog2(FIFO_DEPTH):0]    rptr,     // from a register in rclk
    output logic [$clog2(FIFO_DEPTH):0]    wptr_s    // write pointer seen in rclk
);
    localparam int PW = $clog2(FIFO_DEPTH) + 1;

    (* ram_style = "block" *) logic [DATA_WIDTH-1:0] mem [FIFO_DEPTH];

    always_ff @(posedge wclk) if (we) mem[waddr] <= wdata;
    always_ff @(posedge rclk) rdata <= mem[raddr];

    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(PW)) u_wptr_x (
        .src_clk(wclk), .src_in_bin(wptr), .dest_clk(rclk), .dest_out_bin(wptr_s));
    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(PW)) u_rptr_x (
        .src_clk(rclk), .src_in_bin(rptr), .dest_clk(wclk), .dest_out_bin(rptr_s));
endmodule
