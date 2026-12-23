// 32-tap symmetric FIR, one sample per clock, 16 pre-added pairs times 16 coefficients (DSP multipliers).
// y = sat16((sum h[k]*x[n-k] + 0x4000) >>> 15), h[k] = h[31-k] from data/coeffs.hex (tap 0 first).
// The history (delay line) shifts only when a sample arrives and is cleared by flush.
module p4_fir_sym (
    input  logic               clk,
    input  logic               flush,
    input  logic               in_valid,
    input  logic signed [15:0] in_data,
    output logic               out_valid,
    output logic signed [15:0] out_data,
    output logic               out_sat
);
    // coefficient table, taps 0..15 (taps 16..31 mirror them): data/coeffs.hex
    function automatic logic signed [16:0] coef(input int k);
        case (k)
            0:       coef = 17'sd31;      // 001f
            1:       coef = -17'sd37;     // ffdb
            2:       coef = -17'sd85;     // ffab
            3:       coef = 17'sd0;
            4:       coef = 17'sd189;     // 00bd
            5:       coef = 17'sd170;     // 00aa
            6:       coef = -17'sd241;    // ff0f
            7:       coef = -17'sd538;    // fde6
            8:       coef = 17'sd0;
            9:       coef = 17'sd981;     // 03d5
            10:      coef = 17'sd812;     // 032c
            11:      coef = -17'sd1098;   // fbb6
            12:      coef = -17'sd2471;   // f659
            13:      coef = 17'sd0;
            14:      coef = 17'sd6348;    // 18cc
            default: coef = 17'sd11995;   // 2edb
        endcase
    endfunction

    logic signed [15:0] xd  [0:31];
    logic signed [16:0] pre [0:15];
    logic signed [33:0] mul [0:15];
    logic signed [34:0] t1  [0:7];
    logic signed [35:0] t2  [0:3];
    logic signed [36:0] t3  [0:1];
    logic signed [37:0] t4;
    logic signed [22:0] y23;
    logic        [6:0]  vp = 7'd0;
    logic               ovf;
    logic               unused_lo;

    always_ff @(posedge clk) begin
        if (flush) begin
            for (int i = 0; i < 32; i++) xd[i] <= 16'sd0;
        end else if (in_valid) begin
            xd[0] <= in_data;
            for (int i = 1; i < 32; i++) xd[i] <= xd[i-1];
        end
        vp <= {vp[5:0], in_valid & ~flush};
    end

    always_ff @(posedge clk) begin
        for (int k = 0; k < 16; k++) pre[k] <= 17'(xd[k]) + 17'(xd[31-k]);
    end

    always_ff @(posedge clk) begin
        for (int k = 0; k < 16; k++) mul[k] <= pre[k] * coef(k);
    end

    // adder tree; the rounding constant 0x4000 is added in the first level
    always_ff @(posedge clk) begin
        t1[0] <= 35'(mul[0]) + 35'(mul[1]) + 35'sd16384;
        for (int j = 1; j < 8; j++) t1[j] <= 35'(mul[2*j]) + 35'(mul[2*j+1]);
        for (int j = 0; j < 4; j++) t2[j] <= 36'(t1[2*j]) + 36'(t1[2*j+1]);
        for (int j = 0; j < 2; j++) t3[j] <= 37'(t2[2*j]) + 37'(t2[2*j+1]);
        t4  <= 38'(t3[0]) + 38'(t3[1]);
    end

    // arithmetic shift right 15 (bits 14:0 are dropped)
    assign y23       = t4[37:15];
    assign unused_lo = ^t4[14:0];
    assign ovf       = (y23[22:15] != 8'h00) && (y23[22:15] != 8'hFF);

    always_ff @(posedge clk) begin
        out_valid <= vp[6];
        out_sat   <= ovf;
        if (ovf) out_data <= y23[22] ? 16'sh8000 : 16'sh7FFF;
        else     out_data <= y23[15:0];
    end
endmodule
