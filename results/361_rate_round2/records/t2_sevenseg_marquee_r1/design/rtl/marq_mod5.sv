// Combinational x mod len for x in 0..31 and len in 1..16 (restoring division, 5 steps).
// The result is below len, so it is below 16 and fits 4 bits.
module marq_mod5 (
    input  logic [4:0] x,
    input  logic [4:0] len,
    output logic [3:0] r
);
    always_comb begin
        logic [4:0] rem;
        logic [5:0] sh;
        rem = 5'd0;
        sh  = 6'd0;
        for (int i = 4; i >= 0; i--) begin
            sh = {rem, x[i]};
            if (sh >= {1'b0, len}) sh = sh - {1'b0, len};
            rem = sh[4:0];
        end
        r = rem[3:0];
    end
endmodule
