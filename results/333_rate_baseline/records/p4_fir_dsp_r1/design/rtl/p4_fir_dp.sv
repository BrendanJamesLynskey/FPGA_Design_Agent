// p4_fir_dp: dp_clk datapath of the 32-tap symmetric FIR (coefficients of data/coeffs.hex, tap 0 first).
// One sample per dp_clk. 16 pre-adders (h[k] + h[31-k]) and 16 multipliers (DSP48E2), pipelined adder tree,
// round (+0x4000), shift 15, saturate to 16 bits. Fixed latency from the FIFO read to the output write: 10 dp_clk.
// Control: ep_in (CLEAR epoch) flushes history and pipeline and aborts the run; seq_in starts a run of run_n_in samples.
// Reset model reprogram: every register has an initial value; there is no reset input.
//
// Two readings of the input sample (spec.yaml does not give its signedness): two's complement (-32768..32767) or
// plain unsigned (0..65535). Chosen: unsigned, because model.py (the contract the bench checks bit for bit) filters
// the raw 16-bit value without sign extension. The coefficients are signed Q1.15 and the output is signed.
module p4_fir_dp (
    input  logic        clk,
    input  logic [1:0]  ep_in,       // CLEAR epoch seen in dp_clk (from xpm_cdc_gray)
    input  logic [1:0]  seq_in,      // RUN sequence seen in dp_clk
    input  logic [10:0] run_n_in,    // samples of the run, stable before seq_in changes
    input  logic        in_empty,
    input  logic [17:0] in_dout,     // {epoch tag, sample}
    output logic        in_rd_en,
    output logic        out_wr_en,
    output logic [15:0] out_din,
    output logic [1:0]  ack_ep,      // epoch applied (flush done)
    output logic [31:0] done_cnt,    // results written since power-up (free running)
    output logic [31:0] sat_cnt      // saturated results since power-up (free running)
);
    // Taps 0..15 of data/coeffs.hex (symmetric: h[k] = h[31-k]); tap 0 in the low 16 bits.
    localparam logic [255:0] COEFF_P = {
        16'h2edb, 16'h18cc, 16'h0000, 16'hf659, 16'hfbb6, 16'h032c, 16'h03d5, 16'h0000,
        16'hfde6, 16'hff0f, 16'h00aa, 16'h00bd, 16'h0000, 16'hffab, 16'hffdb, 16'h001f};

    logic [1:0]  ep_prev = 2'd0;
    logic [1:0]  seq_prev = 2'd0;
    logic        chg_q = 1'b0;
    logic [10:0] run_left = 11'd0;
    logic        run_nz = 1'b0;
    logic [9:0]  vp = 10'd0;

    logic        chg, seq_chg, take, scrub;
    logic [1:0]  tag_d;

    assign chg     = (ep_in != ep_prev);
    assign seq_chg = (seq_in != seq_prev);
    // Tag of the head entry against the epoch seen: 0 current, 1 newer (wait for the epoch), 2 or 3 stale (discard).
    assign tag_d   = in_dout[17:16] - ep_in;
    assign take    = run_nz && !in_empty && (tag_d == 2'd0) && !chg;
    assign scrub   = !in_empty && tag_d[1] && !chg;
    assign in_rd_en = take || scrub;

    always_ff @(posedge clk) begin
        ep_prev  <= ep_in;
        seq_prev <= seq_in;
        chg_q    <= chg;
        if (chg) begin
            ack_ep   <= ep_in;
            run_left <= 11'd0;
            run_nz   <= 1'b0;
        end else if (seq_chg) begin
            run_left <= run_n_in;
            run_nz   <= (run_n_in != 11'd0);
        end else if (take) begin
            run_left <= run_left - 11'd1;
            run_nz   <= (run_left != 11'd1);
        end
        vp <= chg ? 10'd0 : {vp[8:0], take};
    end

    // ---- stage 1: sample register, stage 2: history ----
    logic [15:0] x_d = 16'd0;
    logic [15:0] hist [0:31];
    initial for (int i = 0; i < 32; i++) hist[i] = 16'd0;

    always_ff @(posedge clk) begin
        x_d <= in_dout[15:0];
        if (chg_q) begin
            for (int i = 0; i < 32; i++) hist[i] <= 16'd0;
        end else if (vp[0]) begin
            hist[0] <= x_d;
            for (int i = 1; i < 32; i++) hist[i] <= hist[i-1];
        end
    end

    // ---- stage 3: pre-add of the symmetric pairs (17 bit unsigned value, held in 18 bit signed) ----
    logic signed [17:0] pre [0:15];
    // ---- stage 4: multiply (18 x 16 signed) ----
    (* use_dsp = "yes" *) logic signed [33:0] prod [0:15];
    initial for (int i = 0; i < 16; i++) begin pre[i] = 18'sd0; prod[i] = 34'sd0; end

    always_ff @(posedge clk) begin
        for (int k = 0; k < 16; k++) begin
            pre[k]  <= {2'b00, hist[k]} + {2'b00, hist[31-k]};
            prod[k] <= pre[k] * $signed(COEFF_P[16*k +: 16]);
        end
    end

    // ---- stages 5..8: adder tree (exact) ----
    logic signed [34:0] a1 [0:7];
    logic signed [35:0] a2 [0:3];
    logic signed [36:0] a3 [0:1];
    logic signed [37:0] a4;
    initial begin
        for (int i = 0; i < 8; i++) a1[i] = 35'sd0;
        for (int i = 0; i < 4; i++) a2[i] = 36'sd0;
        a3[0] = 37'sd0; a3[1] = 37'sd0; a4 = 38'sd0;
    end

    always_ff @(posedge clk) begin
        for (int j = 0; j < 8; j++) a1[j] <= {prod[2*j][33], prod[2*j]} + {prod[2*j+1][33], prod[2*j+1]};
        for (int j = 0; j < 4; j++) a2[j] <= {a1[2*j][34], a1[2*j]} + {a1[2*j+1][34], a1[2*j+1]};
        for (int j = 0; j < 2; j++) a3[j] <= {a2[2*j][35], a2[2*j]} + {a2[2*j+1][35], a2[2*j+1]};
        a4 <= {a3[0][36], a3[0]} + {a3[1][36], a3[1]};
    end

    // ---- stage 9: round (+0x4000) and shift right 15 (23 bits kept); stage 10: saturate ----
    logic signed [22:0] rnd = 23'sd0;
    logic [15:0]        y_q = 16'd0;
    logic               sat_q = 1'b0;
    logic               hi, lo;

    always_ff @(posedge clk) rnd <= 23'((a4 + 38'sd16384) >>> 15);

    // It fits 16 bits signed when rnd[22:15] are all equal.
    assign hi = !rnd[22] && (|rnd[21:15]);
    assign lo = rnd[22] && !(&rnd[21:15]);

    always_ff @(posedge clk) begin
        sat_q <= hi || lo;
        if (hi)      y_q <= 16'h7fff;
        else if (lo) y_q <= 16'h8000;
        else         y_q <= rnd[15:0];
    end

    assign out_wr_en = vp[9];
    assign out_din   = y_q;

    always_ff @(posedge clk) begin
        if (vp[9]) begin
            done_cnt <= done_cnt + 32'd1;
            if (sat_q) sat_cnt <= sat_cnt + 32'd1;
        end
    end

    initial begin
        ack_ep   = 2'd0;
        done_cnt = 32'd0;
        sat_cnt  = 32'd0;
    end
endmodule
