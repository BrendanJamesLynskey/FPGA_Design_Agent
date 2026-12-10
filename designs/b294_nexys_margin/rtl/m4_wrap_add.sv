// m4_wrap_add.sv: the carry-chain test circuit of brief 294. A 128-bit adder, one clock from operand registers to the sum register
// (a chain of 32 CARRY4), driven so that the carry ripples the whole chain on about 28 % of the clocks, and compared every clock with a
// slower adder (three stages of 16-bit segments). The comparison is on chip: an error count and a 128-bit mask of every bit that was
// ever wrong. The same ports toward m4_core as nv_wrap_adc has, plus the two error outputs.
//
// Operands, from the 32-bit LFSR word w of each clock (t = w[2:0]): t 0..2: a = all ones, b = 1 (sum 0: full ripple up); t 3..5: a = all
// ones, b = 0 (sum all ones: the ripple collapses); t 6, 7: a = the last four LFSR words, b = the same with the two 64-bit halves swapped.
// Stages: A (window and t registered), B (operand registers, two copies: fast adder and slow adder), C (fast sum; slow adder's segment
// sums, carries out and propagates), D (slow adder's carry into each segment; fast sum delayed), E (slow sum; fast sum delayed again), F (difference),
// G (error mask, per-segment any), H (error count).
// The fold word of the signature is the XOR of the four 32-bit words of the fast sum.

module m4_wrap_add #(
    parameter int NCYC = 1 << 22
) (
    input  logic         clk,
    input  logic         rst,
    input  logic         start,
    input  logic [31:0]  lfsr,
    output logic         fold_v,
    output logic [31:0]  fold_d,
    output logic         fin,
    output logic [23:0]  errcnt,
    output logic [127:0] errmask
);
    localparam int W = 128, SEG = 16, NS = W / SEG;

    logic         gen;
    logic [24:0]  left;
    logic [127:0] sr;
    logic [2:0]   ty;
    logic [8:0]   v;                          // valid bits of stages A..I
    (* DONT_TOUCH = "true" *) logic [127:0] a_f, b_f;     // fast adder's operands
    (* DONT_TOUCH = "true" *) logic [127:0] a_r, b_r;     // slow adder's operands
    (* DONT_TOUCH = "true" *) logic [127:0] sum_f;
    logic [127:0] d1, d2;
    logic [SEG-1:0] seg_s [NS];
    logic [NS-1:0]  seg_g, seg_p;
    logic [SEG-1:0] seg_s2 [NS];
    logic [NS-1:0]  cin;
    logic [127:0] sum_r;
    logic [127:0] diff;
    logic [NS-1:0] anyp;
    logic         nz;

    logic [127:0] na, nb;
    always_comb begin
        if (ty < 3'd3)      begin na = '1; nb = 128'd1; end
        else if (ty < 3'd6) begin na = '1; nb = 128'd0; end
        else                begin na = sr; nb = {sr[63:0], sr[127:64]}; end
    end

    // the slow adder's lookahead: carry into segment s from the generate and propagate of segments below
    logic [NS-1:0] cin_n;
    assign cin_n[0] = 1'b0;
    for (genvar s = 1; s < NS; s++) begin : g_cin
        assign cin_n[s] = seg_g[s-1] | (seg_p[s-1] & cin_n[s-1]);
    end

    always_ff @(posedge clk) begin
        fold_v <= 1'b0;
        if (rst) begin
            gen <= 1'b0; fin <= 1'b0; left <= '0; v <= '0; errcnt <= '0; errmask <= '0; sr <= '0; ty <= '0; anyp <= '0; diff <= '0;
        end else begin
            // control
            if (start) begin
                gen <= 1'b1; left <= 25'(NCYC); fin <= 1'b0; errcnt <= '0; errmask <= '0; v <= '0; sr <= '0; anyp <= '0; diff <= '0;
            end else begin
                if (gen) begin
                    left <= left - 25'd1;
                    if (left == 25'd1) gen <= 1'b0;
                end
                v <= {v[7:0], gen};
                if (gen) begin sr <= {sr[95:0], lfsr}; ty <= lfsr[2:0]; end                       // stage A
                if (!gen && v == 9'd0 && left == 25'd0) fin <= 1'b1;
                // stage F -> G: the mask and the per-segment any
                diff <= (d2 ^ sum_r) & {W{v[4]}};
                errmask <= errmask | diff;
                for (int s = 0; s < NS; s++) anyp[s] <= |diff[s*SEG +: SEG];
                if (nz) errcnt <= errcnt + 24'd1;
                // fold word: stage D's delayed fast sum
                fold_v <= v[3];
                fold_d <= d1[31:0] ^ d1[63:32] ^ d1[95:64] ^ d1[127:96];
            end
        end
    end
    // pipeline data (no reset: only the valid bits matter)
    always_ff @(posedge clk) begin
        a_f <= na; b_f <= nb; a_r <= na; b_r <= nb;                            // stage B
        sum_f <= a_f + b_f;                                                      // stage C (the path under test)
        for (int s = 0; s < NS; s++) begin
            {seg_g[s], seg_s[s]} <= 17'(a_r[s*SEG +: SEG]) + 17'(b_r[s*SEG +: SEG]);
            seg_p[s] <= &(a_r[s*SEG +: SEG] ^ b_r[s*SEG +: SEG]);
        end
        d1 <= sum_f;                                                             // stage D
        cin <= cin_n;
        for (int s = 0; s < NS; s++) seg_s2[s] <= seg_s[s];
        d2 <= d1;                                                                // stage E
        for (int s = 0; s < NS; s++) sum_r[s*SEG +: SEG] <= seg_s2[s] + SEG'(cin[s]);
        nz <= |anyp;
    end
endmodule
