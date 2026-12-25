// 32-tap symmetric FIR datapath on clk_dsp: one sample per clock, fixed latency of 9 clocks after x_valid.
// y = saturate16((sum h[k]*x[n-k] + 0x4000) >>> 15), exact 37-bit sum.
// The history (delay line) shifts only when a sample is valid, so it persists between runs; hclr zeroes it.
module p4_fir_dsp_pipe (
    input  logic               clk,
    input  logic               hclr,
    input  logic               x_valid,
    input  logic signed [15:0] x,
    output logic               y_valid,
    output logic [15:0]        y,
    output logic               y_sat
);
    // data/coeffs.hex, tap 0 first, Q1.15; h[k] = h[31-k], so the first 16 are the pair coefficients.
    function automatic logic signed [15:0] coef(input int k);
        case (k)
            0:       coef = 16'h001f;
            1:       coef = 16'hffdb;
            2:       coef = 16'hffab;
            3:       coef = 16'h0000;
            4:       coef = 16'h00bd;
            5:       coef = 16'h00aa;
            6:       coef = 16'hff0f;
            7:       coef = 16'hfde6;
            8:       coef = 16'h0000;
            9:       coef = 16'h03d5;
            10:      coef = 16'h032c;
            11:      coef = 16'hfbb6;
            12:      coef = 16'hf659;
            13:      coef = 16'h0000;
            14:      coef = 16'h18cc;
            15:      coef = 16'h2edb;
            default: coef = 16'h0000;
        endcase
    endfunction

    // history: d[0] is the newest sample
    logic signed [15:0] d [0:31];
    always_ff @(posedge clk) begin
        if (hclr) begin
            for (int i = 0; i < 32; i++) d[i] <= 16'sd0;
        end else if (x_valid) begin
            d[0] <= x;
            for (int i = 1; i < 32; i++) d[i] <= d[i-1];
        end
    end

    logic signed [32:0] m [0:15];
    for (genvar k = 0; k < 16; k++) begin : g_tap
        p4_fir_dsp_tap #(.COEF(coef(k))) u_tap (.clk(clk), .a(d[k]), .b(d[31-k]), .m(m[k]));
    end

    // pipelined adder tree
    logic signed [33:0] s1 [0:7];
    logic signed [34:0] s2 [0:3];
    logic signed [35:0] s3 [0:1];
    logic signed [36:0] s4;
    logic signed [21:0] rs;            // (sum + 0x4000) >>> 15
    logic        [14:0] unused_r_lo;   // bits shifted out
    always_ff @(posedge clk) begin
        for (int i = 0; i < 8; i++) s1[i] <= {m[2*i][32], m[2*i]} + {m[2*i+1][32], m[2*i+1]};
        for (int i = 0; i < 4; i++) s2[i] <= {s1[2*i][33], s1[2*i]} + {s1[2*i+1][33], s1[2*i+1]};
        for (int i = 0; i < 2; i++) s3[i] <= {s2[2*i][34], s2[2*i]} + {s2[2*i+1][34], s2[2*i+1]};
        s4 <= {s3[0][35], s3[0]} + {s3[1][35], s3[1]};
        {rs, unused_r_lo} <= s4 + 37'sd16384;
    end

    always_ff @(posedge clk) begin
        if (rs > 22'sd32767) begin
            y <= 16'h7fff;
            y_sat <= 1'b1;
        end else if (rs < -22'sd32768) begin
            y <= 16'h8000;
            y_sat <= 1'b1;
        end else begin
            y <= rs[15:0];
            y_sat <= 1'b0;
        end
    end

    // valid chain: d, pre-add, product, s1, s2, s3, s4, r, y
    logic [8:0] vq;
    always_ff @(posedge clk) begin
        if (hclr) vq <= '0;
        else      vq <= {vq[7:0], x_valid};
    end
    assign y_valid = vq[8];
endmodule
