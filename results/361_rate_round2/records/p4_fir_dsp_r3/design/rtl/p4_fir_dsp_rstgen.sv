// Reset generator: active-high rst on clk, held while the MMCM is unlocked and for 16 clocks after lock.
module p4_fir_dsp_rstgen (
    input  logic clk,
    input  logic locked,
    output logic rst
);
    logic locked_s;
    xpm_cdc_single #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_lock (
        .src_clk(1'b0), .src_in(locked), .dest_clk(clk), .dest_out(locked_s));

    logic [4:0] cnt = 5'd0;
    logic       rst_q = 1'b1;
    always_ff @(posedge clk) begin
        if (!locked_s) begin
            cnt   <= 5'd0;
            rst_q <= 1'b1;
        end else if (cnt != 5'd16) begin
            cnt <= cnt + 5'd1;
        end else begin
            rst_q <= 1'b0;
        end
    end
    assign rst = rst_q;
endmodule
