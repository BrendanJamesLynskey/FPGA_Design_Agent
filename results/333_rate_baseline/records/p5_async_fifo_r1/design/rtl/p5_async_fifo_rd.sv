// Reader domain (gt_refclk): FIFO read side, PRBS-31 checker, INJECT, SLOW_READ, reader counters,
// snapshot capture of the reader counters. Every input from clk_25 arrives through a CDC primitive in the core.
module p5_async_fifo_rd #(
    parameter int AW            = 9,
    parameter int SLOW_READ_DIV = 8,
    parameter int PRBS_SEED     = 2147483647,
    parameter int INJECT_BIT    = 0
) (
    input  logic          gt_clk,
    input  logic          rst,          // active high, synchronous to gt_clk (released synchronously)
    input  logic          run_g,
    input  logic          slow_g,
    input  logic [3:0]    clr_cnt_g,    // CLEAR event counter, as seen in this domain
    input  logic [3:0]    inj_cnt_g,    // INJECT event counter, as seen in this domain
    input  logic [AW:0]   wptr_g,       // FIFO write pointer, as seen in this domain
    output logic [AW:0]   rptr,
    output logic          rd_en,
    output logic [AW-1:0] rd_addr,
    input  logic [31:0]   rd_q,
    input  logic          snap_req,     // level from the snapshot request handshake
    input  logic          snap_rcv,
    output logic          snap_send,
    output logic [95:0]   snap_cap      // {UNDERFLOWS, DATA_ERRS, WORDS_R}
);
    localparam logic [30:0] SEED  = PRBS_SEED[30:0];
    localparam int          SLW   = (SLOW_READ_DIV > 1) ? $clog2(SLOW_READ_DIV) : 1;
    localparam logic [SLW-1:0] SLOW_LAST = SLW'(SLOW_READ_DIV - 1);

    logic [3:0]     clr_prev, inj_prev;
    logic           clr_ev, inj_ev;
    logic           flushing;
    logic [AW:0]    flush_tgt;
    logic [SLW-1:0] slow_cnt;
    logic           slow_ok, empty, rd_fire;
    logic           dvalid, chk, inj_pend;
    logic [30:0]    rseq, rseq_nx;
    logic [31:0]    rword, word_in;
    logic [31:0]    wr_cnt, err_cnt, unf_cnt;
    logic           snap_req_q;
    logic [1:0]     sst;

    p5_prbs31_word u_rprbs (.state_i(rseq), .state_o(rseq_nx), .word_o(rword));

    assign clr_ev  = (clr_cnt_g != clr_prev);
    assign inj_ev  = (inj_cnt_g != inj_prev);
    assign slow_ok = !slow_g || (slow_cnt == '0);
    assign empty   = (wptr_g == rptr);
    // A read is issued only when the FIFO is not empty, so UNDERFLOWS below stays 0 by construction;
    // the counter is kept as the spec's tripwire.
    assign rd_fire = run_g && slow_ok && !empty && !flushing && !clr_ev;
    assign rd_en   = rd_fire;
    assign rd_addr = rptr[AW-1:0];
    assign chk     = dvalid && !clr_ev;
    // INJECT flips one bit of the received word before the check (once, while pending).
    assign word_in = rd_q ^ (inj_pend ? (32'd1 << INJECT_BIT) : 32'd0);

    always_ff @(posedge gt_clk) begin
        clr_prev   <= clr_cnt_g;
        inj_prev   <= inj_cnt_g;
        snap_req_q <= snap_req;
        if (rst) begin
            rptr      <= '0;
            flushing  <= 1'b0;
            flush_tgt <= '0;
            dvalid    <= 1'b0;
            inj_pend  <= 1'b0;
            rseq      <= SEED;
            wr_cnt    <= '0;
            err_cnt   <= '0;
            unf_cnt   <= '0;
            slow_cnt  <= '0;
        end else begin
            slow_cnt <= (slow_cnt == SLOW_LAST) ? '0 : slow_cnt + 1'b1;
            // INJECT stays pending until a word is checked; a second INJECT while pending is ignored.
            inj_pend <= (inj_pend && !chk) || (inj_ev && !inj_pend);
            if (clr_ev) begin
                // CLEAR: restart counters and the checker sequence, discard what the FIFO holds now.
                // The discard is a pointer walk (1 word per clock) so the read pointer only ever counts up.
                flushing  <= 1'b1;
                flush_tgt <= wptr_g;
                dvalid    <= 1'b0;
                rseq      <= SEED;
                wr_cnt    <= '0;
                err_cnt   <= '0;
                unf_cnt   <= '0;
            end else begin
                if (flushing) begin
                    if (rptr == flush_tgt) flushing <= 1'b0;
                    else                   rptr     <= rptr + 1'b1;
                end
                if (rd_fire) rptr <= rptr + 1'b1;
                if (run_g && slow_ok && !flushing && empty && rd_fire) unf_cnt <= unf_cnt + 1'b1;
                dvalid <= rd_fire;
                if (chk) begin
                    rseq   <= rseq_nx;
                    wr_cnt <= wr_cnt + 1'b1;
                    if (word_in != rword) err_cnt <= err_cnt + 1'b1;
                end
            end
        end
    end

    // Snapshot of the reader counters: captured at one instant, sent to clk_25 by the handshake.
    always_ff @(posedge gt_clk) begin
        if (rst) begin
            sst       <= 2'd0;
            snap_send <= 1'b0;
            snap_cap  <= '0;
        end else begin
            case (sst)
                2'd0: if (snap_req && !snap_req_q) begin
                    snap_cap  <= {unf_cnt, err_cnt, wr_cnt};
                    snap_send <= 1'b1;
                    sst       <= 2'd1;
                end
                2'd1: if (snap_rcv) begin
                    snap_send <= 1'b0;
                    sst       <= 2'd2;
                end
                2'd2: if (!snap_rcv) sst <= 2'd0;
                default: sst <= 2'd0;
            endcase
        end
    end
endmodule
