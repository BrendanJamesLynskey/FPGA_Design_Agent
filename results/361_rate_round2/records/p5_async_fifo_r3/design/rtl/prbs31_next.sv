// prbs31_next: WIDTH steps of the PRBS-31 LFSR (x^31 + x^28 + 1) in one clock.
// The first new bit is the MSB of word_o (same order as model.py _next_word).
module prbs31_next #(
    parameter int unsigned WIDTH = 32
) (
    input  logic [30:0]       state_i,
    output logic [30:0]       state_o,
    output logic [WIDTH-1:0]  word_o
);
    logic [30:0] s_v;
    logic        b_v;

    always_comb begin
        s_v    = state_i;
        b_v    = 1'b0;
        word_o = '0;
        for (int i = 0; i < WIDTH; i++) begin
            b_v    = s_v[30] ^ s_v[27];
            s_v    = {s_v[29:0], b_v};
            word_o = {word_o[WIDTH-2:0], b_v};
        end
        state_o = s_v;
    end
endmodule
