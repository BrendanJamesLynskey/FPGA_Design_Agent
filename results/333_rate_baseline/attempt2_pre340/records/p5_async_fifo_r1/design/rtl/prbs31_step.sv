// One PRBS-31 word step: x^31 + x^28 + 1, 32 new bits per word, first new bit is the MSB of the word.
module prbs31_step (
    input  logic [30:0] state_i,
    output logic [30:0] state_o,
    output logic [31:0] word_o
);
    logic [30:0] s_v;
    logic [31:0] w_v;
    logic        nb_v;

    always_comb begin
        s_v = state_i;
        w_v = '0;
        nb_v = 1'b0;
        for (int i = 0; i < 32; i++) begin
            nb_v = s_v[30] ^ s_v[27];
            s_v = {s_v[29:0], nb_v};
            w_v = {w_v[30:0], nb_v};
        end
    end

    assign state_o = s_v;
    assign word_o = w_v;
endmodule
