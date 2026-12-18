// PRBS-31 (x^31 + x^28 + 1): DATA_WIDTH bits per word, first generated bit is the word's LSB.
module prbs31_step #(
    parameter int DATA_WIDTH = 32
) (
    input  logic [30:0]            state,
    output logic [30:0]            next_state,
    output logic [DATA_WIDTH-1:0]  word
);
    always_comb begin
        logic [30:0] s;
        logic        b;
        s = state;
        word = '0;
        for (int i = 0; i < DATA_WIDTH; i++) begin
            b = s[30] ^ s[27];
            s = {s[29:0], b};
            word[i] = b;
        end
        next_state = s;
    end
endmodule
