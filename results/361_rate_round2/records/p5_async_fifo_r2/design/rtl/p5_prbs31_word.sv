// PRBS-31 (x^31 + x^28 + 1), 32 new bits per word. Combinational.
// The first feedback bit generated is the most significant bit of the word.
module p5_prbs31_word (
    input  logic [30:0] s_in,   // generator state before the word
    output logic [30:0] s_out,  // generator state after the word
    output logic [31:0] word
);
    function automatic logic [62:0] step32(input logic [30:0] s0);
        logic [30:0] s;
        logic [31:0] w;
        logic        fb;
        s = s0;
        w = '0;
        for (int i = 0; i < 32; i++) begin
            fb = s[30] ^ s[27];
            s  = {s[29:0], fb};
            w  = {w[30:0], fb};
        end
        step32 = {s, w};
    endfunction

    logic [62:0] r;
    assign r     = step32(s_in);
    assign s_out = r[62:32];
    assign word  = r[31:0];
endmodule
