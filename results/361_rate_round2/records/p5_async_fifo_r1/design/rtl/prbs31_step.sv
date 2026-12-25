// prbs31_step: W new bits of the PRBS-31 sequence (x^31 + x^28 + 1) in one clock.
// The first generated bit is the most significant bit of the word.
module prbs31_step #(
    parameter int W = 32
) (
    input  logic [30:0]  s,
    output logic [30:0]  s_next,
    output logic [W-1:0] word
);
    always_comb begin
        logic [30:0] t;
        logic        b;
        t    = s;
        word = '0;
        for (int i = 0; i < W; i++) begin
            b    = t[30] ^ t[27];
            t    = {t[29:0], b};
            word = {word[W-2:0], b};
        end
        s_next = t;
    end
endmodule
