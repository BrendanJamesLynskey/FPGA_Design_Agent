// Takes MMCM locked, synchronises it into clk (asynchronous assert, synchronous release) and
// holds rst high RESET_HOLD_CYCLES clocks after lock.
module p3_reset_gen #(
    parameter int RESET_HOLD_CYCLES = 8
) (
    input  logic clk,
    input  logic locked,
    output logic rst
);
    logic unlocked_s;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_lock (
        .src_arst(~locked), .dest_clk(clk), .dest_arst(unlocked_s));

    logic [7:0] cnt = 8'd0;
    logic       rst_r = 1'b1;
    always_ff @(posedge clk) begin
        if (unlocked_s) begin
            cnt   <= 8'd0;
            rst_r <= 1'b1;
        end else if (cnt == 8'(RESET_HOLD_CYCLES)) begin
            rst_r <= 1'b0;
        end else begin
            cnt <= cnt + 8'd1;
        end
    end
    assign rst = rst_r;
endmodule
