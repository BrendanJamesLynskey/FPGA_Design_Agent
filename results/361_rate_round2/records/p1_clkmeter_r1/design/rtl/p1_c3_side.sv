// c3_clk domain of the clock meter: free-running edge counter and LED 0 blink.
// Reset model reprogram: registers take initial values, no reset input.
module p1_c3_side #(
    parameter int LED0_HALF_PERIOD_CYCLES = 12500000
) (
    input  logic        c3_clk,
    input  logic        led_en_c3,   // LED_EN, already synchronised to c3_clk
    output logic [31:0] edge_cnt,    // free-running count of c3_clk rising edges
    output logic        led0_g       // blink gated by led_en_c3
);
    logic [31:0] l0cnt = 32'd0;
    logic        l0    = 1'b0;
    logic [31:0] cnt   = 32'd0;
    logic        g     = 1'b0;

    always_ff @(posedge c3_clk) begin
        cnt <= cnt + 32'd1;
        if (l0cnt == 32'(LED0_HALF_PERIOD_CYCLES - 1)) begin
            l0cnt <= 32'd0;
            l0    <= ~l0;
        end else begin
            l0cnt <= l0cnt + 32'd1;
        end
        g <= l0 & led_en_c3;
    end

    assign edge_cnt = cnt;
    assign led0_g   = g;
endmodule
