// Holds the internal active-high synchronous rst for HOLD_CYCLES clk cycles after the MMCM locks.
// Reset model reprogram: rst starts at 1 from the configuration, no reset input.
module rst_gen #(
    parameter int HOLD_CYCLES = 8
) (
    input  logic clk,
    input  logic locked,
    output logic rst
);
    localparam int CW = $clog2(HOLD_CYCLES + 1);
    logic locked_s;
    logic [CW-1:0] cnt = '0;
    logic rst_r = 1'b1;

    // locked comes from the MMCM with no clk-domain source: take it through a synchroniser.
    xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_lock (
        .src_clk(1'b0), .src_in(locked), .dest_clk(clk), .dest_out(locked_s));

    always_ff @(posedge clk) begin
        if (!locked_s) begin
            cnt   <= '0;
            rst_r <= 1'b1;
        end else if (cnt == CW'(HOLD_CYCLES)) begin
            rst_r <= 1'b0;
        end else begin
            cnt <= cnt + 1'b1;
        end
    end
    assign rst = rst_r;
endmodule
