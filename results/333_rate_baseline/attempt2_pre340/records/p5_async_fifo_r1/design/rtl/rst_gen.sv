// Reset synchronisers: rst (active high, asynchronous) asserts at once in each domain and is released
// synchronously there after two clocks (xpm_cdc_async_rst).
module rst_gen (
    input  logic clk_wr,
    input  logic clk_rd,
    input  logic rst,
    output logic rst_w,
    output logic rst_r
);
    xpm_cdc_async_rst #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_w (
        .dest_clk(clk_wr), .src_arst(rst), .dest_arst(rst_w));
    xpm_cdc_async_rst #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_r (
        .dest_clk(clk_rd), .src_arst(rst), .dest_arst(rst_r));
endmodule
