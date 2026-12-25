// prbs_reader: gt_refclk reader. Pops a word whenever the FIFO is not empty (so after RUN is cleared it keeps
// reading until the FIFO is drained), at most one pop per SLOW_PERIOD clocks when SLOW_READ is set.
// Each popped word is compared with the reader's own PRBS-31 copy; a word flagged start-of-sequence restarts that
// copy from the seed first. Events from the register clock arrive as synchronised event counters (no pulse crossing):
// a change of a counter is one event.
//   INJECT: flips bit 0 of the next word popped, before the check, once.
//   CLEAR : zeroes WORDS_R / DATA_ERRS / UNDERFLOWS.
//   SNAPSHOT: latches the three counters and sends them to the register clock by the snapshot handshake.
// Reset: the event baselines (inj_p, clr_p, snap_p) follow the synchronised counters while rst is high, so a
// stale counter value still in the synchroniser after a reset is never taken as an event.
module prbs_reader #(
    parameter int unsigned DW          = 32,
    parameter logic [30:0] SEED        = 31'h7FFFFFFF,
    parameter int unsigned SLOW_PERIOD = 8
) (
    input  logic        clk,
    input  logic        rst,          // from reset_sync: asserts asynchronously, releases synchronously
    input  logic        slow,         // SLOW_READ, synchronised
    input  logic        empty,
    input  logic        underflow,
    input  logic [DW:0] rdata,
    output logic        rd_en,
    input  logic [3:0]  inj_cnt,      // event counters, synchronised
    input  logic [3:0]  clr_cnt,
    input  logic [3:0]  snap_cnt,
    output logic        err_any,
    output logic [95:0] snap_data,
    output logic        snap_send,
    input  logic        snap_rcv
);
    localparam int unsigned CW = (SLOW_PERIOD > 2) ? $clog2(SLOW_PERIOD) : 1;
    localparam logic [CW-1:0] COOL_LOAD = CW'(SLOW_PERIOD - 1);

    logic [31:0]   words_r, errs, unf;
    logic [CW-1:0] cool;
    logic [30:0]   rprbs, pst, nst;
    logic [DW-1:0] exp_w, got;
    logic          valid1, valid2, mis2, inj_pend, mis, again;
    logic [3:0]    inj_p, clr_p, snap_p;
    logic          inj_ev, clr_ev, snap_ev, pop;

    assign pop    = ~empty & (cool == '0);
    assign rd_en  = pop;

    assign inj_ev  = (inj_cnt  != inj_p);
    assign clr_ev  = (clr_cnt  != clr_p);
    assign snap_ev = (snap_cnt != snap_p);

    // check stage: rdata holds the word popped one clock ago
    assign pst = rdata[DW] ? SEED : rprbs;
    prbs31_next #(.WIDTH(DW)) u_nx (.state_i(pst), .state_o(nst), .word_o(exp_w));
    assign got = rdata[DW-1:0] ^ {{(DW-1){1'b0}}, inj_pend};
    assign mis = (got != exp_w);

    always_ff @(posedge clk) begin
        if (rst) begin
            cool      <= '0;
            rprbs     <= SEED;
            valid1    <= 1'b0;
            valid2    <= 1'b0;
            mis2      <= 1'b0;
            inj_pend  <= 1'b0;
            inj_p     <= inj_cnt;
            clr_p     <= clr_cnt;
            snap_p    <= snap_cnt;
            words_r   <= '0;
            errs      <= '0;
            unf       <= '0;
            err_any   <= 1'b0;
        end else begin
            inj_p  <= inj_cnt;
            clr_p  <= clr_cnt;
            snap_p <= snap_cnt;

            // pacing
            if (pop)             cool <= slow ? COOL_LOAD : '0;
            else if (cool != '0) cool <= cool - 1'b1;

            // stage 1: compare
            valid1 <= pop;
            valid2 <= valid1;
            mis2   <= mis;
            if (valid1) begin
                rprbs    <= nst;
                inj_pend <= 1'b0;
            end
            if (inj_ev) inj_pend <= 1'b1;   // flips the next word popped after this clock

            // stage 2: count
            if (clr_ev) begin
                words_r <= '0;
                errs    <= '0;
                unf     <= '0;
            end else begin
                if (valid2)        words_r <= words_r + 32'd1;
                if (valid2 & mis2) errs    <= errs + 32'd1;
                if (underflow)     unf     <= unf + 32'd1;
            end
            err_any <= (errs != 32'd0) | (unf != 32'd0);
        end
    end

    // snapshot: latch at the event, send by handshake; a request that arrives during a transfer is kept (again)
    always_ff @(posedge clk) begin
        if (rst) begin
            snap_send <= 1'b0;
            again     <= 1'b0;
            snap_data <= '0;
        end else begin
            if (snap_send) begin
                if (snap_rcv) snap_send <= 1'b0;
                if (snap_ev)  again     <= 1'b1;
            end else if ((snap_ev | again) & ~snap_rcv) begin
                snap_data <= {unf, errs, words_r};
                snap_send <= 1'b1;
                again     <= 1'b0;
            end else if (snap_ev) begin
                again <= 1'b1;
            end
        end
    end
endmodule
