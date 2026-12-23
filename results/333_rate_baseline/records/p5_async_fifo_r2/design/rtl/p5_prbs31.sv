// PRBS-31 (x^31 + x^28 + 1): 32 new bits per word, first bit is the word's MSB.
module p5_prbs31 (
    input  logic [30:0] s_i,
    output logic [30:0] s_o,
    output logic [31:0] w_o
);
    logic [30:0] t_v;
    logic        n_v;
    always_comb begin
        t_v = s_i;
        w_o = 32'd0;
        n_v = 1'b0;
        for (int i = 0; i < 32; i++) begin
            n_v = t_v[30] ^ t_v[27];
            t_v = {t_v[29:0], n_v};
            w_o = {w_o[30:0], n_v};
        end
        s_o = t_v;
    end
endmodule
