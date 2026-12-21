// fir_pipe: 32-tap symmetric FIR datapath, one sample per clock, clk_dp domain only.
// h[k] == h[31-k] (data/coeffs.hex, tap 0 first), so x[n-k] and x[n-31+k] are added before one
// multiplier per pair: 16 multipliers. Latency from in_v to out_v is 9 clocks.
//   stage 0 xr (input register)      stage 1 ad (pre-adder)       stage 2 m (product)
//   stages 3..6 adder tree           stage 7 yq (+ 0x4000, >>> 15)  stage 8 saturate to 16 bits
// clr (synchronous) zeroes the history and drops everything in flight; the history persists otherwise.
module fir_pipe (
    input  logic        clk,
    input  logic        clr,
    input  logic        in_v,
    input  logic [15:0] in_x,
    output logic        out_v,
    output logic [15:0] out_y,
    output logic        out_sat
);
    // coeffs.hex taps 0..15 (taps 16..31 mirror them); tap k at bits [16*k +: 16]
    localparam logic [255:0] COEF_V = {
        16'h2edb, 16'h18cc, 16'h0000, 16'hf659, 16'hfbb6, 16'h032c, 16'h03d5, 16'h0000,
        16'hfde6, 16'hff0f, 16'h00aa, 16'h00bd, 16'h0000, 16'hffab, 16'hffdb, 16'h001f};

    logic signed [15:0] xr;
    logic signed [15:0] dl [31];     // dl[j] = sample j+1 samples back
    logic signed [15:0] hs [32];     // hs[k] = x[n-k] while v[0] is set
    logic [8:0]         v;
    (* use_dsp = "yes" *) logic signed [32:0] m [16];
    logic signed [16:0] ad [16];
    logic signed [33:0] l1 [8];
    logic signed [34:0] l2 [4];
    logic signed [35:0] l3 [2];
    logic signed [36:0] l4;
    logic signed [36:0] sum_r;
    logic signed [21:0] yq;
    logic        [15:0] res;
    logic               res_sat;
    wire                _unused_ok = &{1'b0, sum_r[14:0]};

    assign hs[0] = xr;
    for (genvar j = 1; j < 32; j++) begin : g_hs
        assign hs[j] = dl[j-1];
    end

    always_ff @(posedge clk) begin
        xr <= in_x;
        if (clr) v <= 9'd0;
        else     v <= {v[7:0], in_v};
    end

    always_ff @(posedge clk) begin
        if (clr) begin
            for (int j = 0; j < 31; j++) dl[j] <= 16'sd0;
        end else if (v[0]) begin
            dl[0] <= xr;
            for (int j = 1; j < 31; j++) dl[j] <= dl[j-1];
        end
    end

    for (genvar k = 0; k < 16; k++) begin : g_tap
        wire signed [15:0] coef = COEF_V[16*k +: 16];
        always_ff @(posedge clk) begin
            ad[k] <= {hs[k][15], hs[k]} + {hs[31-k][15], hs[31-k]};
            m[k]  <= ad[k] * coef;
        end
    end

    for (genvar i = 0; i < 8; i++) begin : g_l1
        always_ff @(posedge clk) l1[i] <= {m[2*i][32], m[2*i]} + {m[2*i+1][32], m[2*i+1]};
    end
    for (genvar i = 0; i < 4; i++) begin : g_l2
        always_ff @(posedge clk) l2[i] <= {l1[2*i][33], l1[2*i]} + {l1[2*i+1][33], l1[2*i+1]};
    end
    for (genvar i = 0; i < 2; i++) begin : g_l3
        always_ff @(posedge clk) l3[i] <= {l2[2*i][34], l2[2*i]} + {l2[2*i+1][34], l2[2*i+1]};
    end
    assign sum_r = l4 + 37'sd16384;        // ROUND_CONST 0x4000
    always_ff @(posedge clk) begin
        l4 <= {l3[0][35], l3[0]} + {l3[1][35], l3[1]};
        yq <= sum_r[36:15];                // arithmetic shift right by 15 (SHIFT)
    end

    always_comb begin
        if (yq > 22'sd32767)        res = 16'h7fff;
        else if (yq < -22'sd32768)  res = 16'h8000;
        else                        res = yq[15:0];
        // Reading chosen: an output that equals 0x7FFF or 0x8000 counts as saturated (as model.py does).
        res_sat = (res == 16'h7fff) || (res == 16'h8000);
    end
    always_ff @(posedge clk) begin
        out_y   <= res;
        out_sat <= res_sat;
    end
    assign out_v = v[8];
endmodule
