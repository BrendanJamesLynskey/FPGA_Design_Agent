// Muxed-clock domain: 64-bit binary counter, an independently coded Gray twin and the checks.
// All registers take power-up values (reset model reprogram); the clock may stop during a switch.
module p6_mux_domain (
    input  logic        clk,      // mux_clk
    output logic [31:0] cnt_lo,   // counter low 32 bits (binary)
    output logic [31:0] errs      // MUX_ERRS count
);
    logic [63:0] cnt    = 64'd0;
    logic [63:0] prev   = 64'd0;
    logic [63:0] gry    = 64'd0;  // Gray twin, advanced with the Gray increment rule (no binary)
    logic        armed  = 1'b0;
    logic        err_q  = 1'b0;
    logic [31:0] errs_r = 32'd0;

    logic [63:0] low, gry_n, cnt_g;
    logic        err_g, err_i;

    always_comb begin
        low   = gry & (~gry + 64'd1);                    // lowest set bit
        cnt_g = cnt ^ (cnt >> 1);
        if (^gry) gry_n = gry ^ ((low << 1) | ({64{low[63]}} & low));  // odd parity: flip left of lowest 1
        else      gry_n = gry ^ 64'd1;                   // even parity: flip bit 0
        err_g = (gry != cnt_g);                          // twin disagrees with counter
        err_i = armed && (cnt != (prev + 64'd1));        // counter not previous + 1
    end

    always_ff @(posedge clk) begin
        cnt   <= cnt + 64'd1;
        prev  <= cnt;
        gry   <= gry_n;
        armed <= 1'b1;
        err_q <= err_g | err_i;
        if (err_q) errs_r <= errs_r + 32'd1;
    end

    assign errs   = errs_r;
    assign cnt_lo = cnt[31:0];
endmodule
