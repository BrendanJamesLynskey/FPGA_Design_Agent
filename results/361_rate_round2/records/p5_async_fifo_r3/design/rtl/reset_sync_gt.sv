// reset_sync_gt: reset synchroniser for the gt_refclk (reader) domain.
// Asynchronous assert, synchronous release (xpm_cdc_async_rst), active high in and out.
module reset_sync_gt (
    input  logic clk,
    input  logic rst_in,
    output logic rst_out
);
    xpm_cdc_async_rst #(
        .DEST_SYNC_FF   (4),
        .INIT_SYNC_FF   (0),
        .RST_ACTIVE_HIGH(1)
    ) u_rst (
        .dest_arst(rst_out),
        .dest_clk (clk),
        .src_arst (rst_in)
    );
endmodule
