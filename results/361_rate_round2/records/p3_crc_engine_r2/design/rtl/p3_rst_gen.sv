// p3_rst_gen: internal active-high synchronous rst, held RST_HOLD_CYCLES clk cycles after the MMCM locks.
// locked enters through xpm_cdc_async_rst (asynchronous assert, synchronous release).
module p3_rst_gen #(
    parameter int RST_HOLD_CYCLES = 8
) (
    input  logic clk,
    input  logic locked,
    output logic rst
);
    logic locked_s;  // active low: 0 while the MMCM is not locked
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_lock_sync (
        .src_arst(locked), .dest_clk(clk), .dest_arst(locked_s));

    logic [3:0] cnt = 4'd0;
    logic       rst_q = 1'b1;
    always_ff @(posedge clk) begin
        if (!locked_s) begin
            cnt   <= 4'd0;
            rst_q <= 1'b1;
        end else if (cnt == 4'(RST_HOLD_CYCLES)) begin
            rst_q <= 1'b0;
        end else begin
            cnt <= cnt + 4'd1;
        end
    end
    assign rst = rst_q;
endmodule
