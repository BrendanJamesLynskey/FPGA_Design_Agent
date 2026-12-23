// Power-on reset generator: rst (active high) is held for HOLD+1 clk cycles after configuration.
// Reset model "reprogram": the registers start from their initial values, no reset input exists.
module p6_rst_gen #(
    parameter int HOLD = 16  // 1 to 254
) (
    input  logic clk,
    output logic rst
);
    logic [7:0] cnt = 8'd0;
    logic       rst_q = 1'b1;

    always_ff @(posedge clk) begin
        if (cnt == 8'(HOLD)) begin
            rst_q <= 1'b0;
        end else begin
            cnt <= cnt + 8'd1;
        end
    end

    assign rst = rst_q;
endmodule
