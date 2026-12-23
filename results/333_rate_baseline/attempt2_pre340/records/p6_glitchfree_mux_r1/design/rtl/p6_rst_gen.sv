// Power-up reset generator: rst is high for HOLD clocks after configuration (reset model reprogram: initial values).
// Two registered copies: rst for synchronous users (jtag_bus), rst_arst for the asynchronous-assert synchroniser.
module p6_rst_gen #(
    parameter int HOLD = 8
) (
    input  logic clk,
    output logic rst,
    output logic rst_arst
);
    logic [3:0] cnt = 4'd0;
    logic       rst_s = 1'b1;
    logic       rst_a = 1'b1;
    always_ff @(posedge clk) begin
        if (cnt != 4'(HOLD)) cnt <= cnt + 4'd1;
        rst_s <= (cnt < 4'(HOLD - 1));
        rst_a <= (cnt < 4'(HOLD - 1));
    end
    assign rst      = rst_s;
    assign rst_arst = rst_a;
endmodule
