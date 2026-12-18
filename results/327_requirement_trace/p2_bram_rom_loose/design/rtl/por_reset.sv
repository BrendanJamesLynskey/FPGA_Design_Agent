// Power-on reset: active-high synchronous rst held for HOLD clocks after configuration.
// Reset model "reprogram": the counter starts from its initial value at configuration.
module por_reset #(
    parameter int HOLD = 8
) (
    input  logic clk,
    output logic rst
);
    localparam int W = $clog2(HOLD + 1);
    logic [W-1:0] cnt = '0;
    logic         rst_q = 1'b1;

    always_ff @(posedge clk) begin
        if (cnt == W'(HOLD - 1)) rst_q <= 1'b0;
        else cnt <= cnt + 1'b1;
    end

    assign rst = rst_q;
endmodule
