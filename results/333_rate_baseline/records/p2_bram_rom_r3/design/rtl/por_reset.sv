// Power-up reset generator: holds an active-high, synchronous rst for HOLD clocks after configuration.
module por_reset #(
    parameter int HOLD = 16
) (
    input  logic clk,
    output logic rst
);
    localparam int W = $clog2(HOLD + 1);
    logic [W-1:0] cnt = '0;
    logic         released = 1'b0;     // power-up value 0: still holding rst

    always_ff @(posedge clk) begin
        if (!released) begin
            cnt <= cnt + 1'b1;
            if (cnt == W'(HOLD - 1)) released <= 1'b1;
        end
    end

    assign rst = ~released;
endmodule
