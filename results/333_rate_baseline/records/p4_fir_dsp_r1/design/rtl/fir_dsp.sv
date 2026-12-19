// fir_dsp: 32-tap symmetric FIR, one sample per clock, clk_dsp domain.
// y[n] = sat16((sum_k h[k]*x[n-k] + 0x4000) >>> 15), exact sum in 36 bits.
// Input samples are 16-bit two's complement (spec REQ-02).
// Symmetry h[k] = h[31-k]: pre-add x[n-k] + x[n-31+k], 16 multiplies.
// Coefficients are the 16 distinct taps of data/coeffs.hex (tap 0 first, Q1.15); taps 16..31 mirror them.
// Pipeline (clock cycles after x_v): hist 1, pre-add 2, multiply 3, adder tree 4..7, round 8, saturate 9.
module fir_dsp (
    input  logic               clk,
    input  logic               clr,      // synchronous: zero the history and drop everything in flight
    input  logic               x_v,
    input  logic signed [15:0] x_d,
    output logic               y_v,
    output logic [15:0]        y_d,
    output logic               y_sat
);
    // h[15] .. h[0] of data/coeffs.hex, 16 bits each
    localparam logic [255:0] COEFS = {
        16'h2edb, 16'h18cc, 16'h0000, 16'hf659, 16'hfbb6, 16'h032c, 16'h03d5, 16'h0000,
        16'hfde6, 16'hff0f, 16'h00aa, 16'h00bd, 16'h0000, 16'hffab, 16'hffdb, 16'h001f
    };

    function automatic logic signed [16:0] ext17(input logic signed [15:0] v);
        return {v[15], v};
    endfunction

    function automatic logic signed [35:0] ext36(input logic [32:0] v);
        return {{3{v[32]}}, v};
    endfunction

    // ---- stage 1: history (x[n-k] at hist[k]); persists across runs, zeroed only by clr ----
    logic signed [15:0] hist [0:31];
    logic               v1, v2, v3;
    always_ff @(posedge clk) begin
        if (clr) begin
            for (int i = 0; i < 32; i++) hist[i] <= 16'sd0;
        end else if (x_v) begin
            hist[0] <= x_d;
            for (int i = 1; i < 32; i++) hist[i] <= hist[i-1];
        end
        v1 <= x_v & ~clr;
        v2 <= v1 & ~clr;
        v3 <= v2 & ~clr;
    end

    // ---- stage 2: pre-add; stage 3: multiply (16 products, flattened) ----
    logic [16*33-1:0] prod;
    for (genvar k = 0; k < 16; k++) begin : g_tap
        localparam logic signed [15:0] HK = COEFS[16*k +: 16];
        logic signed [16:0] ad_r;
        logic signed [32:0] ad_x, hk_x;
        (* use_dsp = "yes" *) logic signed [32:0] p_r;
        assign ad_x = {{16{ad_r[16]}}, ad_r};
        assign hk_x = {{17{HK[15]}}, HK};
        always_ff @(posedge clk) begin
            ad_r <= ext17(hist[k]) + ext17(hist[31-k]);
            p_r  <= ad_x * hk_x;
        end
        assign prod[33*k +: 33] = p_r;
    end

    // ---- stages 4..7: adder tree, 36-bit exact ----
    logic signed [35:0] s1 [0:7];
    logic signed [35:0] s2 [0:3];
    logic signed [35:0] s3 [0:1];
    logic signed [35:0] acc;
    logic               v4, v5, v6, v7;
    always_ff @(posedge clk) begin
        for (int j = 0; j < 8; j++)
            s1[j] <= ext36(prod[33*(2*j) +: 33]) + ext36(prod[33*(2*j+1) +: 33]);
        for (int j = 0; j < 4; j++) s2[j] <= s1[2*j] + s1[2*j+1];
        for (int j = 0; j < 2; j++) s3[j] <= s2[2*j] + s2[2*j+1];
        acc <= s3[0] + s3[1];
        v4 <= v3 & ~clr;
        v5 <= v4 & ~clr;
        v6 <= v5 & ~clr;
        v7 <= v6 & ~clr;
    end

    // ---- stage 8: + ROUND_CONST (0x4000), 37 bits so the add cannot wrap ----
    logic [36:0] rnd;
    logic        v8;
    always_ff @(posedge clk) begin
        rnd <= {acc[35], acc} + 37'd16384;
        v8  <= v7 & ~clr;
    end
    logic unused_rnd_lo;                     // the shifted-out 15 bits of the rounded sum
    assign unused_rnd_lo = &{1'b0, rnd[14:0]};

    // ---- stage 9: >>> 15 and saturate to 16 bits ----
    logic sat_w;
    assign sat_w = (rnd[36:30] != 7'h00) && (rnd[36:30] != 7'h7f);
    always_ff @(posedge clk) begin
        y_v   <= v8 & ~clr;
        y_sat <= sat_w;
        if (sat_w) y_d <= rnd[36] ? 16'h8000 : 16'h7fff;
        else       y_d <= rnd[30:15];
    end
endmodule
