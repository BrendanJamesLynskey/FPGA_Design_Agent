// Input synchronisers of the debounce bank: one 2-flop synchroniser per input,
// cleared (masked) by reset.
module debounce_bank (
    input  logic        clk,
    input  logic        rst,     // synchronous, active high
    input  logic [15:0] raw,     // asynchronous inputs
    output logic [15:0] s2       // synchronised levels
);
    logic [15:0] s2_raw;
    logic        v1, v2;

    xpm_cdc_array_single #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1),
        .SRC_INPUT_REG(0), .WIDTH(16)
    ) u_sync (
        .dest_out(s2_raw), .dest_clk(clk), .src_clk(1'b0), .src_in(raw)
    );

    // "Reset clears the synchronisers": the XPM flops cannot be reset, so the
    // synchronised level is masked until two clocks after reset release, which
    // is when freshly cleared flops would show the input.
    always_ff @(posedge clk) begin
        if (rst) begin
            v1 <= 1'b0;
            v2 <= 1'b0;
        end else begin
            v1 <= 1'b1;
            v2 <= v1;
        end
    end
    assign s2 = s2_raw & {16{v2}};
endmodule
