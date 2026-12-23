// PRBS-31 (x^31 + x^28 + 1), 32 new bits per word, bit i of the word is the i-th new bit.
module p5_prbs31 (
    input  logic [30:0] s_i,   // LFSR state
    output logic [31:0] w_o,   // the next 32-bit word
    output logic [30:0] s_o    // state after the word
);
    always_comb begin : p_word
        logic [30:0] s;
        logic        b;
        s   = s_i;
        w_o = 32'h0;
        for (int i = 0; i < 32; i++) begin
            b      = s[30] ^ s[27];
            s      = {s[29:0], b};
            w_o[i] = b;
        end
        s_o = s;
    end
endmodule
