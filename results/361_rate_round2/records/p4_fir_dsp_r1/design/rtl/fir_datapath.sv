// fir_datapath: 32-tap symmetric FIR, one sample per clk_dp clock, fixed latency of 9 clocks from valid_in to valid_out.
// x[n-k] and x[n-31+k] are added first (17 bit), then 16 multipliers on DSP slices, an adder tree, the rounding
// constant 0x4000 once at the end, a shift by 15 and a saturation to 16 bit. Only the history and the valid flags
// are reset (by clr, synchronous); the data pipeline registers are not.
module fir_datapath (
    input  logic               clk_dp,
    input  logic               clr,
    input  logic               valid_in,
    input  logic signed [15:0] x_in,
    output logic               valid_out,
    output logic signed [15:0] y_out,
    output logic               sat_out
);
    // Coefficients h[0..15] of data/coeffs.hex (Q1.15), h[k] at bits [16k+15:16k]; h[31-k] = h[k].
    localparam logic [255:0] HP = {
        16'h2edb, 16'h18cc, 16'h0000, 16'hf659, 16'hfbb6, 16'h032c, 16'h03d5, 16'h0000,
        16'hfde6, 16'hff0f, 16'h00aa, 16'h00bd, 16'h0000, 16'hffab, 16'hffdb, 16'h001f};

    // Stage 1: input register and the history of the 31 previous samples.
    logic signed [15:0] x1;
    logic signed [15:0] hist [0:30];
    logic [8:0]         vp = '0;      // vp[0] is aligned with x1, vp[8] with y_out

    always_ff @(posedge clk_dp) begin
        x1 <= x_in;
        if (clr) begin
            vp <= '0;
            for (int i = 0; i < 31; i++) hist[i] <= '0;
        end else begin
            vp <= {vp[7:0], valid_in};
            if (vp[0]) begin
                hist[0] <= x1;
                for (int i = 1; i < 31; i++) hist[i] <= hist[i-1];
            end
        end
    end

    // xs[0] = x[n], xs[j] = x[n-j]
    logic signed [15:0] xs [0:31];
    always_comb begin
        xs[0] = x1;
        for (int j = 1; j < 32; j++) xs[j] = hist[j-1];
    end

    // Stage 2: pre-adders (17 bit).
    logic signed [16:0] pre [0:15];
    always_ff @(posedge clk_dp) begin
        for (int k = 0; k < 16; k++) pre[k] <= {xs[k][15], xs[k]} + {xs[31-k][15], xs[31-k]};
    end

    // Stage 3: 16 multipliers, DSP48E2.
    logic signed [32:0] mq [0:15];
    for (genvar k = 0; k < 16; k++) begin : g_mac
        localparam logic signed [15:0] HK = HP[16*k +: 16];
        (* use_dsp = "yes" *) logic signed [32:0] m;
        always_ff @(posedge clk_dp) m <= pre[k] * HK;
        assign mq[k] = m;
    end

    // Stages 4..7: adder tree, 16 -> 8 -> 4 -> 2 -> 1.
    logic signed [33:0] a1 [0:7];
    logic signed [34:0] a2 [0:3];
    logic signed [35:0] a3 [0:1];
    logic signed [36:0] a4;
    always_ff @(posedge clk_dp) begin
        for (int i = 0; i < 8; i++) a1[i] <= 34'(mq[2*i]) + 34'(mq[2*i+1]);
        for (int i = 0; i < 4; i++) a2[i] <= 35'(a1[2*i]) + 35'(a1[2*i+1]);
        for (int i = 0; i < 2; i++) a3[i] <= 36'(a2[2*i]) + 36'(a2[2*i+1]);
        a4 <= 37'(a3[0]) + 37'(a3[1]);
    end

    // Stage 8: rounding constant added once, then the shift by 15 (arithmetic).
    logic signed [22:0] yfull;
    always_ff @(posedge clk_dp) yfull <= 23'((38'(a4) + 38'sd16384) >>> 15);

    // Stage 9: saturation to 16 bit.
    logic in_range;
    assign in_range = (yfull[22:15] == 8'h00) || (yfull[22:15] == 8'hFF);
    always_ff @(posedge clk_dp) begin
        sat_out <= !in_range;
        if (in_range)      y_out <= yfull[15:0];
        else if (yfull[22]) y_out <= 16'sh8000;
        else               y_out <= 16'sh7FFF;
    end
    assign valid_out = vp[8];
endmodule
