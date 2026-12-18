// fir_dp: 32-tap symmetric FIR in dp_clk, one sample per clock.
// y[n] = saturate16((sum_k h[k]*x[n-k] + 0x4000) >>> 15), h[k] = h[31-k] (data/coeffs.hex, tap 0 first;
// the same values are written below as constants so that no file path is needed in synthesis or simulation).
// 16 multipliers use the pre-added pairs x[n-k] + x[n-31+k].
//
// Pipeline (edges after the read of the input FIFO): E0 delay line, E1 A/D regs, E2 pre-add, E3 multiply,
// E4..E7 adder tree, E8 + rounding constant and shift, E9 saturate -> output FIFO write.
//
// Command word (from clk through a handshake): {clear, n[11:0]}. Clear aborts a run, zeroes history and
// counters, resets the output FIFO and answers with an ack message. A run of n samples answers with a
// done message {0, SAT_COUNT, SAMPLES_DONE} after the n-th result is written.
module fir_dp (
    input  logic        dp_clk,
    input  logic        dp_rst,
    input  logic        cmd_req,       // dest_req of the command handshake
    input  logic [12:0] cmd_data,      // dest_out of the command handshake
    input  logic        in_empty,
    input  logic [15:0] in_dout,
    output logic        in_rd_en,
    output logic        out_rst,       // output FIFO reset, synchronous to dp_clk
    input  logic        out_wr_busy,
    output logic        out_wr_en,
    output logic [15:0] out_din,
    output logic        st_send,
    output logic [64:0] st_in,
    input  logic        st_rcv
);
    // ---- coefficients: tap 0 first, symmetric ----
    function automatic logic signed [15:0] coef(input int k);
        case (k)
            0:  coef = 16'sh001f;
            1:  coef = 16'shffdb;
            2:  coef = 16'shffab;
            3:  coef = 16'sh0000;
            4:  coef = 16'sh00bd;
            5:  coef = 16'sh00aa;
            6:  coef = 16'shff0f;
            7:  coef = 16'shfde6;
            8:  coef = 16'sh0000;
            9:  coef = 16'sh03d5;
            10: coef = 16'sh032c;
            11: coef = 16'shfbb6;
            12: coef = 16'shf659;
            13: coef = 16'sh0000;
            14: coef = 16'sh18cc;
            default: coef = 16'sh2edb;
        endcase
    endfunction

    localparam logic signed [37:0] ROUND = 38'sd16384;

    typedef enum logic [1:0] {S_IDLE, S_WAIT, S_DROP} snd_t;

    // ---- control ----
    logic        cmd_req_q;
    logic        clr_r;
    logic        running;
    logic [11:0] rem, outrem;
    logic [31:0] done_cnt, sat_cnt;
    logic [9:0]  v;
    logic        pend_done, ack_pend, clr_pend;
    logic [7:0]  clr_seen;
    logic [4:0]  rcnt;
    snd_t        snd_st;

    wire        cmd_vld = cmd_req && !cmd_req_q;
    wire        cmd_clr = cmd_data[12];
    wire [11:0] cmd_n   = cmd_data[11:0];

    assign in_rd_en = running && (rem != 12'd0) && !in_empty;

    // ---- datapath registers ----
    logic signed [15:0] d [32];
    logic signed [15:0] a_r [16];
    logic signed [15:0] d_r [16];
    logic signed [16:0] ad [16];
    (* use_dsp = "yes" *) logic signed [32:0] m [16];
    logic signed [33:0] s1 [8];
    logic signed [34:0] s2 [4];
    logic signed [35:0] s3 [2];
    logic signed [36:0] s4;
    logic signed [22:0] s5;      // (sum + 0x4000) >>> 15
    logic        o_sat;

    // delay line: the only datapath registers that are reset (history is zero after reset or CLEAR)
    always_ff @(posedge dp_clk) begin
        if (dp_rst || clr_r) begin
            for (int i = 0; i < 32; i++) d[i] <= 16'sd0;
        end else if (in_rd_en) begin
            d[0] <= $signed(in_dout);
            for (int i = 1; i < 32; i++) d[i] <= d[i-1];
        end
    end

    // free-running arithmetic pipeline (no reset, no enable: valid bits qualify the results)
    always_ff @(posedge dp_clk) begin
        for (int k = 0; k < 16; k++) begin
            a_r[k] <= d[k];
            d_r[k] <= d[31-k];
            ad[k]  <= 17'(a_r[k]) + 17'(d_r[k]);
            m[k]   <= 33'(ad[k]) * 33'(coef(k));
        end
        for (int j = 0; j < 8; j++) s1[j] <= 34'(m[2*j]) + 34'(m[2*j+1]);
        for (int j = 0; j < 4; j++) s2[j] <= 35'(s1[2*j]) + 35'(s1[2*j+1]);
        for (int j = 0; j < 2; j++) s3[j] <= 36'(s2[2*j]) + 36'(s2[2*j+1]);
        s4 <= 37'(s3[0]) + 37'(s3[1]);
        s5 <= 23'((38'(s4) + ROUND) >>> 15);
        // in range when the top bits agree (bits 22:15 of s5); then the 16-bit result is s5[15:0]
        if (s5[22:15] == 8'h00 || s5[22:15] == 8'hFF) begin
            out_din <= s5[15:0];
            o_sat   <= 1'b0;
        end else begin
            out_din <= s5[22] ? 16'h8000 : 16'h7FFF;
            o_sat   <= 1'b1;
        end
    end

    assign out_wr_en = v[9];

    always_ff @(posedge dp_clk) begin
        if (dp_rst) begin
            cmd_req_q <= 1'b0;
            clr_r     <= 1'b0;
            running   <= 1'b0;
            rem       <= '0;
            outrem    <= '0;
            done_cnt  <= '0;
            sat_cnt   <= '0;
            v         <= '0;
            pend_done <= 1'b0;
            ack_pend  <= 1'b0;
            clr_pend  <= 1'b0;
            clr_seen  <= '0;
            rcnt      <= 5'd16;
            out_rst   <= 1'b1;
            st_send   <= 1'b0;
            st_in     <= '0;
            snd_st    <= S_IDLE;
        end else begin
            cmd_req_q <= cmd_req;
            clr_r     <= cmd_vld && cmd_clr;

            // output FIFO reset stretch
            if (rcnt != 5'd0) rcnt <= rcnt - 5'd1;
            out_rst <= (rcnt != 5'd0);

            // status sender: one message at a time
            case (snd_st)
                S_IDLE: begin
                    if (ack_pend) begin
                        st_in    <= {1'b1, 32'd0, 24'd0, clr_seen};
                        st_send  <= 1'b1;
                        ack_pend <= 1'b0;
                        snd_st   <= S_WAIT;
                    end else if (pend_done) begin
                        st_in     <= {1'b0, sat_cnt, done_cnt};
                        st_send   <= 1'b1;
                        pend_done <= 1'b0;
                        snd_st    <= S_WAIT;
                    end
                end
                S_WAIT: begin
                    if (st_rcv) begin
                        st_send <= 1'b0;
                        snd_st  <= S_DROP;
                    end
                end
                default: begin
                    if (!st_rcv) snd_st <= S_IDLE;
                end
            endcase

            // run
            v <= {v[8:0], in_rd_en};
            if (in_rd_en) rem <= rem - 12'd1;
            if (cmd_vld && !cmd_clr && !running && cmd_n != 12'd0) begin
                running <= 1'b1;
                rem     <= cmd_n;
                outrem  <= cmd_n;
            end
            if (v[9]) begin
                done_cnt <= done_cnt + 32'd1;
                if (o_sat) sat_cnt <= sat_cnt + 32'd1;
                outrem   <= outrem - 12'd1;
            end
            if (running && outrem == 12'd0) begin
                running   <= 1'b0;
                pend_done <= 1'b1;
            end

            // clear: output FIFO reset has finished, then tell clk
            if (clr_pend && rcnt == 5'd0 && !out_rst && !out_wr_busy) begin
                clr_pend <= 1'b0;
                ack_pend <= 1'b1;
            end
            if (clr_r) begin
                running   <= 1'b0;
                rem       <= '0;
                outrem    <= '0;
                done_cnt  <= '0;
                sat_cnt   <= '0;
                v         <= '0;
                pend_done <= 1'b0;
                ack_pend  <= 1'b0;   // an unsent ack is replaced by the one after this reset
                clr_pend  <= 1'b1;
                rcnt      <= 5'd16;
                clr_seen  <= clr_seen + 8'd1;
            end
        end
    end
endmodule
