// Reader domain (gt_refclk): pops the FIFO, checks the words against its own PRBS-31 copy, counts, and reports to clk25.
// Control arrives as an 11-bit bundle (handshake destination side); state goes back as a 7 + 3*CW bit payload
// (handshake source side). CLEAR and SNAPSHOT arrive as counts, so back-to-back events are not lost.
//   bundle  : [0] RUN [1] SLOW_READ [2] inject toggle [6:3] clear count [10:7] snapshot count
//   payload : {clr_done[3:0], inj_done, err, is_snap, UNDERFLOWS, DATA_ERRS, WORDS_R}
module rd_side #(
    parameter int CW   = 32,
    parameter int DW   = 32,
    parameter int SEED = 32'h7FFFFFFF,
    parameter int DIV  = 8,
    parameter int H2W  = 7 + 3 * CW
) (
    input  logic            clk,
    input  logic            rst,
    // FIFO read port
    output logic            rd_en,
    output logic            rd_flush,
    input  logic [DW-1:0]   rd_data,
    input  logic            rd_empty,
    input  logic            rd_underflow,
    // control bundle, handshake destination
    input  logic            b_req,
    input  logic [10:0]     b_data,
    // state report, handshake source
    output logic            h2_send,
    input  logic            h2_rcv,
    output logic [H2W-1:0]  h2_data
);
    logic          run_r, slow_r, inj_t_r, inj_d;
    logic [3:0]    clr_seen, clr_done, snap_seen;
    logic          snap_pend;
    logic [2:0]    guard;
    logic [7:0]    slow_cnt;
    logic          pop_d, err_q;
    logic [CW-1:0] words_r, derr, under;
    logic [30:0]   rseq, rseq_n;
    logic [DW-1:0] rword;
    logic [5:0]    status, status_sent;
    logic          can_pop, clr_go, inj_now, mism, snap_go, status_chg, h2_idle;

    prbs31_step #(.DATA_WIDTH(DW)) u_prbs (.state(rseq), .next_state(rseq_n), .word(rword));

    assign clr_go     = (guard == 3'd1);
    assign can_pop    = run_r && (guard == 3'd0) && !rd_empty && (!slow_r || slow_cnt == 8'd0);
    assign rd_en      = can_pop;
    assign rd_flush   = clr_go;
    assign inj_now    = pop_d && (inj_t_r != inj_d);
    assign mism       = (rd_data ^ {{(DW-1){1'b0}}, inj_now}) != rword;
    assign snap_go    = snap_pend && (guard == 3'd0);
    assign status     = {clr_done, inj_d, err_q};
    assign status_chg = (status != status_sent);
    assign h2_idle    = !h2_send && !h2_rcv;

    always_ff @(posedge clk) begin
        if (rst) begin
            run_r       <= 1'b0;
            slow_r      <= 1'b0;
            inj_t_r     <= 1'b0;
            inj_d       <= 1'b0;
            clr_seen    <= '0;
            clr_done    <= '0;
            snap_seen   <= '0;
            snap_pend   <= 1'b0;
            guard       <= '0;
            slow_cnt    <= '0;
            pop_d       <= 1'b0;
            err_q       <= 1'b0;
            words_r     <= '0;
            derr        <= '0;
            under       <= '0;
            rseq        <= SEED[30:0];
            status_sent <= '0;
            h2_send     <= 1'b0;
            h2_data     <= '0;
        end else begin
            pop_d <= can_pop;
            err_q <= (derr != '0) || (under != '0);

            if (guard != 3'd0) guard <= guard - 3'd1;

            if (can_pop)               slow_cnt <= slow_r ? 8'(DIV - 1) : 8'd0;
            else if (slow_cnt != 8'd0) slow_cnt <= slow_cnt - 8'd1;

            // state report: handshake source, one transfer at a time (before the bundle, so a new SNAPSHOT wins)
            if (h2_send && h2_rcv) begin
                h2_send <= 1'b0;
            end else if (h2_idle && (snap_go || status_chg)) begin
                h2_data     <= {clr_done, inj_d, err_q, snap_go, under, derr, words_r};
                status_sent <= status;
                h2_send     <= 1'b1;
                if (snap_go) snap_pend <= 1'b0;
            end

            if (pop_d) begin
                rseq    <= rseq_n;
                words_r <= words_r + 1'b1;
                if (mism) derr <= derr + 1'b1;
            end
            // INJECT: one pending flip, applied to the next word received (bit 0).
            if (inj_now)      inj_d <= ~inj_d;
            if (rd_underflow) under <= under + 1'b1;

            if (b_req) begin
                run_r   <= b_data[0];
                slow_r  <= b_data[1];
                inj_t_r <= b_data[2];
                if (b_data[6:3] != clr_seen) begin
                    clr_seen <= b_data[6:3];
                    guard    <= 3'd4;
                end
                if (b_data[10:7] != snap_seen) begin
                    snap_seen <= b_data[10:7];
                    snap_pend <= 1'b1;
                end
            end

            // CLEAR: the FIFO is flushed by rd_flush on this same clock.
            if (clr_go) begin
                words_r  <= '0;
                derr     <= '0;
                under    <= '0;
                err_q    <= 1'b0;  // error flag drops with the counters, so a snapshot after CLEAR reports it clear
                rseq     <= SEED[30:0];
                slow_cnt <= 8'd0;
                clr_done <= clr_seen;
            end
        end
    end
endmodule
