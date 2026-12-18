// Power-on reset: held for RST_CYCLES clk25 cycles, released synchronously by xpm_cdc_async_rst.
module rst_gen #(
    parameter int RST_CYCLES = 8
) (
    input  logic clk25,
    output logic rst25
);
    logic [$clog2(RST_CYCLES+1)-1:0] cnt = '0;
    logic                            por_q = 1'b1;

    always_ff @(posedge clk25) begin
        if (cnt == RST_CYCLES[$clog2(RST_CYCLES+1)-1:0]) begin
            por_q <= 1'b0;
        end else begin
            cnt <= cnt + 1'b1;
        end
    end

    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst25 (
        .src_arst(por_q), .dest_clk(clk25), .dest_arst(rst25));
endmodule
