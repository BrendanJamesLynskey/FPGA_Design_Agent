// snapshot_xfer: snapshot data from the gt_refclk domain to the clk_25 domain.
// A thin wrapper of xpm_cdc_handshake (internal acknowledge): src_in is held stable while src_send is high,
// dest_out is valid while dest_req is high (and stays until the next transfer).
module snapshot_xfer #(
    parameter int unsigned WIDTH = 96
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             src_send,
    output logic             src_rcv,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out,
    output logic             dest_req
);
    xpm_cdc_handshake #(
        .DEST_EXT_HSK  (0),
        .DEST_SYNC_FF  (3),
        .INIT_SYNC_FF  (0),
        .SIM_ASSERT_CHK(1),
        .SRC_SYNC_FF   (3),
        .WIDTH         (WIDTH)
    ) u_hs (
        .src_clk (src_clk),
        .src_in  (src_in),
        .src_send(src_send),
        .src_rcv (src_rcv),
        .dest_clk(dest_clk),
        .dest_out(dest_out),
        .dest_req(dest_req),
        .dest_ack(1'b0)
    );
endmodule
