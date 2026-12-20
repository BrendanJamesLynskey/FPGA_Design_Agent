// Event crossing by a counter: the source counts events (binary, W bits), xpm_cdc_gray carries the count,
// the destination raises one pulse for every change of the count. No pulse synchroniser is used.
module event_cdc #(
    parameter int W = 4,
    parameter int SYNC_STAGES = 2
) (
    input  logic         src_clk,
    input  logic [W-1:0] src_cnt,
    input  logic         dest_clk,
    input  logic         dest_rst,   // synchronous to dest_clk, active high
    output logic         dest_ev
);
    logic [W-1:0] cnt_d;
    logic [W-1:0] cnt_q;

    xpm_cdc_gray #(.DEST_SYNC_FF(SYNC_STAGES), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(W)) u_cnt_cdc (
        .src_clk(src_clk), .src_in_bin(src_cnt), .dest_clk(dest_clk), .dest_out_bin(cnt_d));

    always_ff @(posedge dest_clk) begin
        cnt_q   <= cnt_d;                                   // follows the count during reset: no event on release
        dest_ev <= (cnt_d != cnt_q) && !dest_rst;
    end
endmodule
