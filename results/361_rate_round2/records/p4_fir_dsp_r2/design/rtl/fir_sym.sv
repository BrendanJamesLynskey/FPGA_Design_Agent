// 32-tap symmetric FIR: 16 multipliers on pre-added pairs x[n-k] + x[n-31+k] (h[k] = h[31-k]).
// Pipeline (clk edges after the one that samples in_valid): delay line, pre-add, multiply, P register,
// four adder levels (rounding constant added in level 1), shift + saturate.  out_valid is 9 clocks
// after in_valid.  The delay line moves only on a valid sample, so history persists between samples.
// Coefficients are the 32 values of data/coeffs.hex (tap 0 first), written here as constants.
module fir_sym #(
    parameter int N_TAPS      = 32,
    parameter int DATA_WIDTH  = 16,
    parameter int COEF_WIDTH  = 16,
    parameter int OUT_SHIFT   = 15,
    parameter int ROUND_CONST = 16384
) (
    input  logic                  clk,
    input  logic                  rst,        // synchronous, clears history and the valid pipeline
    input  logic                  in_valid,
    input  logic [DATA_WIDTH-1:0] in_data,
    output logic                  out_valid,
    output logic [DATA_WIDTH-1:0] out_data,
    output logic                  out_sat
);
    localparam int HALF = N_TAPS / 2;
    localparam int ACCW = 40;              // exact sum is 37 bits (16 + 16 + 5); 40 holds it with the rounding constant
    localparam int PW   = DATA_WIDTH + COEF_WIDTH + 1;
    localparam int EXT  = ACCW - PW;

    // h[k] for k = 0..15, tap 0 in the low 16 bits (h[31-k] is the same value as h[k])
    localparam logic [16*16-1:0] H_PACK = {
        16'h2edb, 16'h18cc, 16'h0000, 16'hf659, 16'hfbb6, 16'h032c, 16'h03d5, 16'h0000,
        16'hfde6, 16'hff0f, 16'h00aa, 16'h00bd, 16'h0000, 16'hffab, 16'hffdb, 16'h001f};

    // ---- delay line (history): reset clears it ----
    logic signed [DATA_WIDTH-1:0] d [N_TAPS];
    always_ff @(posedge clk) begin
        if (rst) begin
            for (int i = 0; i < N_TAPS; i++) d[i] <= '0;
        end else if (in_valid) begin
            d[0] <= $signed(in_data);
            for (int i = 1; i < N_TAPS; i++) d[i] <= d[i-1];
        end
    end

    // ---- valid pipeline: v[0] aligns with d, v[7] with the last adder level ----
    logic [7:0] v;
    always_ff @(posedge clk) begin
        if (rst) v <= '0;
        else     v <= {v[6:0], in_valid};
    end

    // ---- pre-add, multiply, P register (datapath: no reset) ----
    logic signed [DATA_WIDTH:0] s [HALF];
    logic signed [PW-1:0]       m [HALF];
    logic signed [PW-1:0]       p [HALF];
    always_ff @(posedge clk) begin
        for (int k = 0; k < HALF; k++) begin
            s[k] <= {d[k][DATA_WIDTH-1], d[k]} + {d[N_TAPS-1-k][DATA_WIDTH-1], d[N_TAPS-1-k]};
            m[k] <= s[k] * $signed(H_PACK[k*COEF_WIDTH +: COEF_WIDTH]);
            p[k] <= m[k];
        end
    end

    // ---- adder tree (16 -> 8 -> 4 -> 2 -> 1), one register per level ----
    logic signed [ACCW-1:0] l1 [8];
    logic signed [ACCW-1:0] l2 [4];
    logic signed [ACCW-1:0] l3 [2];
    logic signed [ACCW-1:0] l4;
    localparam logic signed [ACCW-1:0] RND = ACCW'(ROUND_CONST);
    always_ff @(posedge clk) begin
        l1[0] <= {{EXT{p[0][PW-1]}}, p[0]} + {{EXT{p[1][PW-1]}}, p[1]} + RND;
        for (int i = 1; i < 8; i++)
            l1[i] <= {{EXT{p[2*i][PW-1]}}, p[2*i]} + {{EXT{p[2*i+1][PW-1]}}, p[2*i+1]};
        for (int i = 0; i < 4; i++) l2[i] <= l1[2*i] + l1[2*i+1];
        for (int i = 0; i < 2; i++) l3[i] <= l2[2*i] + l2[2*i+1];
        l4 <= l3[0] + l3[1];
    end

    // ---- shift (arithmetic), saturate: in range when y[ACCW-1:DATA_WIDTH-1] are all equal ----
    wire signed [ACCW-1:0]       y    = l4 >>> OUT_SHIFT;
    wire [ACCW-DATA_WIDTH:0]     top  = y[ACCW-1:DATA_WIDTH-1];
    wire                         fits = (&top) || !(|top);
    always_ff @(posedge clk) begin
        out_valid <= v[7] && !rst;
        out_sat   <= !fits;
        if (fits)           out_data <= y[DATA_WIDTH-1:0];
        else if (y[ACCW-1]) out_data <= {1'b1, {(DATA_WIDTH-1){1'b0}}};
        else                out_data <= {1'b0, {(DATA_WIDTH-1){1'b1}}};
    end
endmodule
