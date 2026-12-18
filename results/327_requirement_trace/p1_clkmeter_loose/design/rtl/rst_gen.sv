// Startup reset generator: active-high rst held for RESET_HOLD_CYCLES clk cycles after configuration.
// Synchronous, no board pin; registers start from their configuration-time initial values.
module rst_gen #(
    parameter int RESET_HOLD_CYCLES = 16
) (
    input  logic clk,
    output logic rst
);
    logic [7:0] cnt = 8'd0;
    initial rst = 1'b1;
    always_ff @(posedge clk) begin
        if (cnt == 8'(RESET_HOLD_CYCLES - 1)) rst <= 1'b0;
        else cnt <= cnt + 8'd1;
    end
endmodule
