// PRBS-31 (x^31 + x^28 + 1), 32 new bits per word. Bit i of the word is the i-th generated bit
// (least significant first); the state's bit 0 is the newest bit.
module p5_prbs31_word (
    input  logic [30:0] state_i,
    output logic [30:0] state_o,
    output logic [31:0] word_o
);
    always_comb begin
        logic [30:0] st;
        logic        nb;
        st     = state_i;
        word_o = '0;
        for (int i = 0; i < 32; i++) begin
            nb        = st[30] ^ st[27];
            st        = {st[29:0], nb};
            word_o[i] = nb;
        end
        state_o = st;
    end
endmodule
