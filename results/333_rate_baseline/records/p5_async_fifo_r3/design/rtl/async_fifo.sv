// Asynchronous FIFO storage and pointer crossings: a simple dual-port memory (write port on wclk,
// registered read port on rclk, no reset: block RAM data path) and the two gray-coded pointer
// crossings (xpm_cdc_gray, 2 flip-flops each way). The pointer registers and the full/empty
// decisions are kept in the writer and reader domains (p5_wr_domain, p5_rd_domain), which see the
// other side's pointer only through wptr_s / rptr_s.
module async_fifo #(
    parameter int ADDR_WIDTH = 9,
    parameter int DATA_WIDTH = 32
) (
    // write side
    input  logic                  wclk,
    input  logic                  we,
    input  logic [ADDR_WIDTH-1:0] waddr,
    input  logic [DATA_WIDTH-1:0] wdata,
    input  logic [ADDR_WIDTH:0]   wptr,      // write pointer (binary, wclk)
    output logic [ADDR_WIDTH:0]   rptr_s,    // read pointer synchronised into wclk
    // read side
    input  logic                  rclk,
    input  logic                  re,
    input  logic [ADDR_WIDTH-1:0] raddr,
    output logic [DATA_WIDTH-1:0] rdata,
    input  logic [ADDR_WIDTH:0]   rptr,      // read pointer (binary, rclk)
    output logic [ADDR_WIDTH:0]   wptr_s     // write pointer synchronised into rclk
);
    (* ram_style = "block" *) logic [DATA_WIDTH-1:0] mem [0:(1<<ADDR_WIDTH)-1];

    always_ff @(posedge wclk) begin
        if (we) mem[waddr] <= wdata;
    end

    always_ff @(posedge rclk) begin
        if (re) rdata <= mem[raddr];
    end

    xpm_cdc_gray #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(ADDR_WIDTH + 1)) u_wptr_x (
        .src_clk(wclk), .src_in_bin(wptr), .dest_clk(rclk), .dest_out_bin(wptr_s));

    xpm_cdc_gray #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(ADDR_WIDTH + 1)) u_rptr_x (
        .src_clk(rclk), .src_in_bin(rptr), .dest_clk(wclk), .dest_out_bin(rptr_s));
endmodule
