// Power-on reset: holds rst high for HOLD clocks after configuration (reset model: reprogram,
// so the registers take their initial values and there is no reset pin).
module p1_por #(
    parameter int unsigned HOLD = 16
) (
    input  logic clk,
    output logic rst
);
    logic [7:0] cnt = 8'd0;
    logic       rst_r = 1'b1;
    always_ff @(posedge clk) begin
        if (cnt == 8'(HOLD - 1)) begin
            rst_r <= 1'b0;
        end else begin
            cnt <= cnt + 8'd1;
        end
    end
    assign rst = rst_r;
endmodule
