// fir_engine: clk_dp side of the symmetric 32-tap FIR.
//  - command receiver (destination of the clk -> clk_dp xpm_cdc_handshake, DEST_EXT_HSK=1)
//  - run sequencer reading the input FIFO (first-word-fall-through) one sample per clock
//  - 32-sample history, 16 pre-adders, 16 multipliers (DSP48E2), adder tree, +ROUND_CONST, >>> SHIFT, sat16
//  - SAT_COUNT / SAMPLES_DONE counters and the status snapshot (source of the clk_dp -> clk handshake)
//
// Command word: [0] clear, [1] run, [12:2] n (samples of the run), [14:13] run id, [16:15] clear epoch.
// Snapshot word: {epoch_seen[1:0], run_id_seen[1:0], busy, sat[31:0], done[31:0]}.
// Taps h[3], h[8], h[13] (and their mirrors) are zero in data/coeffs.hex, so synthesis drops
// those three multipliers; 13 DSP48E2 remain.
module fir_engine #(
    parameter integer SHIFT = 15,
    parameter integer ROUND_CONST = 16384
) (
    input  logic        clk_dp,
    input  logic        rst_dp,
    // command handshake, destination side
    input  logic        cmd_req,
    input  logic [16:0] cmd_word,
    output logic        cmd_ack,
    // input FIFO read side
    output logic        in_rd_en,
    input  logic [15:0] in_dout,
    input  logic        in_empty,
    // output FIFO write side
    output logic        out_wr_en,
    output logic [15:0] out_din,
    output logic        out_fifo_rst,
    input  logic        out_rst_busy,
    // status snapshot handshake, source side
    output logic [68:0] snap_data,
    output logic        snap_send,
    input  logic        snap_rcv
);
    localparam logic [1:0] C_IDLE = 2'd0;
    localparam logic [1:0] C_CLR  = 2'd1;
    localparam logic [1:0] C_ACK  = 2'd2;
    localparam logic [5:0] DRAIN  = 6'd63;

    // Coefficients h[0..15] of data/coeffs.hex (h[k] = h[31-k]).
    function automatic logic signed [15:0] coef_f(input integer idx);
        case (idx)
            0:  coef_f = 16'sh001f;
            1:  coef_f = 16'shffdb;
            2:  coef_f = 16'shffab;
            3:  coef_f = 16'sh0000;
            4:  coef_f = 16'sh00bd;
            5:  coef_f = 16'sh00aa;
            6:  coef_f = 16'shff0f;
            7:  coef_f = 16'shfde6;
            8:  coef_f = 16'sh0000;
            9:  coef_f = 16'sh03d5;
            10: coef_f = 16'sh032c;
            11: coef_f = 16'shfbb6;
            12: coef_f = 16'shf659;
            13: coef_f = 16'sh0000;
            14: coef_f = 16'sh18cc;
            default: coef_f = 16'sh2edb;
        endcase
    endfunction

    function automatic logic signed [32:0] mul33(input logic signed [16:0] a, input logic signed [15:0] b);
        logic signed [32:0] ae;
        logic signed [32:0] be;
        ae = 33'(a);
        be = 33'(b);
        mul33 = ae * be;
    endfunction

    // ---------------- control ----------------
    logic [1:0]  c_state;
    logic        clr_dp;          // registered flush pulse (held through reset)
    logic        clr_start;
    logic [11:0] todo;
    logic        busy_dp;
    logic [1:0]  run_id_seen;
    logic [1:0]  epoch_seen;
    logic [3:0]  out_rst_cnt;
    logic        out_rst_hold;    // copy of out_fifo_rst for the sequencer (the pin copy goes to the FIFO)
    logic [5:0]  drain_cnt;
    logic        rd_fire;
    logic        any_v;
    logic [9:0]  vp;
    logic        xv_r;
    logic [15:0] x_r;
    logic [31:0] sat_cnt;
    logic [31:0] done_cnt;
    logic        res_sat;
    logic        snap_send_r = 1'b0;

    assign clr_start = (c_state == C_IDLE) && cmd_req && !cmd_ack && cmd_word[0] && !rst_dp;
    assign rd_fire   = (todo != 12'd0) && !in_empty && !clr_dp;
    assign in_rd_en  = rd_fire;
    assign any_v     = (vp != 10'd0) || xv_r;
    assign snap_send = snap_send_r;

    always_ff @(posedge clk_dp) begin
        clr_dp <= rst_dp | clr_start;
        if (rst_dp) begin
            c_state     <= C_IDLE;
            cmd_ack     <= 1'b0;
            epoch_seen  <= 2'd0;
            run_id_seen <= 2'd0;
            busy_dp     <= 1'b0;
            todo        <= 12'd0;
            drain_cnt   <= 6'd0;
        end else begin
            if (rd_fire) todo <= todo - 12'd1;
            // drain: busy ends DRAIN clocks after the last result left the pipeline
            if (!busy_dp || todo != 12'd0 || any_v) drain_cnt <= 6'd0;
            else if (drain_cnt != DRAIN)             drain_cnt <= drain_cnt + 6'd1;
            else                                     busy_dp   <= 1'b0;
            case (c_state)
                C_IDLE: begin
                    if (cmd_req && !cmd_ack) begin
                        if (cmd_word[0]) begin
                            // CLEAR: abort run, reset the output FIFO, then acknowledge
                            c_state <= C_CLR;
                            todo    <= 12'd0;
                            busy_dp <= 1'b0;
                        end else begin
                            if (cmd_word[1] && !busy_dp) begin
                                todo        <= {1'b0, cmd_word[12:2]};
                                busy_dp     <= 1'b1;
                                run_id_seen <= cmd_word[14:13];
                            end
                            c_state <= C_ACK;
                            cmd_ack <= 1'b1;
                        end
                    end
                end
                C_CLR: begin
                    if (out_rst_cnt == 4'd0 && !out_rst_hold && !out_rst_busy) begin
                        epoch_seen <= cmd_word[16:15];
                        c_state    <= C_ACK;
                        cmd_ack    <= 1'b1;
                    end
                end
                default: begin
                    if (!cmd_req) begin
                        cmd_ack <= 1'b0;
                        c_state <= C_IDLE;
                    end
                end
            endcase
        end
    end

    // output FIFO reset: held for a few clocks after reset and after every CLEAR
    always_ff @(posedge clk_dp) begin
        if (rst_dp || clr_start) out_rst_cnt <= 4'd8;
        else if (out_rst_cnt != 4'd0) out_rst_cnt <= out_rst_cnt - 4'd1;
        out_fifo_rst <= rst_dp | clr_start | (out_rst_cnt != 4'd0);
        out_rst_hold <= rst_dp | clr_start | (out_rst_cnt != 4'd0);
    end

    // ---------------- status snapshot ----------------
    always_ff @(posedge clk_dp) begin
        if (rst_dp) begin
            snap_send_r <= snap_send_r & ~snap_rcv;
        end else if (snap_send_r) begin
            if (snap_rcv) snap_send_r <= 1'b0;
        end else if (!snap_rcv) begin
            snap_data   <= {epoch_seen, run_id_seen, busy_dp, sat_cnt, done_cnt};
            snap_send_r <= 1'b1;
        end
    end

    // ---------------- datapath ----------------
    logic signed [15:0] hist  [0:31];
    logic signed [16:0] ad_r  [0:15];
    (* use_dsp = "yes" *) logic signed [32:0] m_r [0:15];
    logic signed [33:0] p_r   [0:15];
    logic signed [34:0] s1_r  [0:7];
    logic signed [35:0] s2_r  [0:3];
    logic signed [36:0] s3_r  [0:1];
    logic signed [39:0] s4_r;
    logic signed [39:0] y_sh;
    logic               sat_hi;
    logic               sat_lo;
    logic        [15:0] res16;

    always_ff @(posedge clk_dp) begin
        x_r  <= in_dout;
        xv_r <= rd_fire;
    end

    // history shift register (zeroed by CLEAR and reset)
    always_ff @(posedge clk_dp) begin
        if (clr_dp) begin
            for (int i = 0; i < 32; i++) hist[i] <= 16'sd0;
        end else if (xv_r) begin
            hist[0] <= $signed(x_r);
            for (int i = 1; i < 32; i++) hist[i] <= hist[i-1];
        end
    end

    always_ff @(posedge clk_dp) begin
        for (int k = 0; k < 16; k++) begin
            ad_r[k] <= {hist[k][15], hist[k]} + {hist[31-k][15], hist[31-k]};
            m_r[k]  <= mul33(ad_r[k], coef_f(k));
            if (k == 0) p_r[k] <= {m_r[k][32], m_r[k]} + 34'(ROUND_CONST);
            else        p_r[k] <= {m_r[k][32], m_r[k]};
        end
        for (int i = 0; i < 8; i++) s1_r[i] <= {p_r[2*i][33], p_r[2*i]} + {p_r[2*i+1][33], p_r[2*i+1]};
        for (int i = 0; i < 4; i++) s2_r[i] <= {s1_r[2*i][34], s1_r[2*i]} + {s1_r[2*i+1][34], s1_r[2*i+1]};
        for (int i = 0; i < 2; i++) s3_r[i] <= {s2_r[2*i][35], s2_r[2*i]} + {s2_r[2*i+1][35], s2_r[2*i+1]};
        s4_r <= {{3{s3_r[0][36]}}, s3_r[0]} + {{3{s3_r[1][36]}}, s3_r[1]};
    end

    assign y_sh   = s4_r >>> SHIFT;
    assign sat_hi = (y_sh > 40'sd32767);
    assign sat_lo = (y_sh < -40'sd32768);

    // result stage: saturate
    always_ff @(posedge clk_dp) begin
        res16   <= sat_hi ? 16'h7fff : (sat_lo ? 16'h8000 : y_sh[15:0]);
        res_sat <= sat_hi | sat_lo;
    end

    // valid pipeline: vp[0] hist, [1] ad, [2] m, [3] p, [4] s1, [5] s2, [6] s3, [7] s4, [8] result
    always_ff @(posedge clk_dp) begin
        if (clr_dp) vp <= 10'd0;
        else        vp <= {vp[8:0], xv_r};
    end

    // output FIFO write, counters
    always_ff @(posedge clk_dp) begin
        out_din   <= res16;
        out_wr_en <= vp[8] & ~clr_dp;
        if (clr_dp) begin
            sat_cnt  <= 32'd0;
            done_cnt <= 32'd0;
        end else if (vp[8]) begin
            done_cnt <= done_cnt + 32'd1;
            if (res_sat) sat_cnt <= sat_cnt + 32'd1;
        end
    end
endmodule
