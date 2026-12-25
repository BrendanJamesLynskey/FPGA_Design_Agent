// Reader and checker, clk_gt domain.
// Reads whenever the FIFO is not empty (SLOW: at most one word per SLOW_DIV clocks), also after RUN falls,
// compares each word with its own PRBS-31 copy and counts words, errors and underflows.
// Pipeline: pop -> v1 (data on f_rdata, compare) -> v2/err2 (count).
module p5_fifo_reader #(
    parameter logic [30:0] SEED     = 31'h7FFFFFFF,
    parameter int          SLOW_DIV = 8
) (
    input  logic        clk,
    input  logic        rst_hard,   // synchronous reset of the domain
    input  logic        flush,      // CLEAR flush window (synchronised level)
    input  logic        run,        // synchronised level
    input  logic        slow,       // synchronised level
    input  logic [1:0]  inj_cnt,    // INJECT request counter (binary, synchronised)
    input  logic [1:0]  snap_cnt,   // SNAPSHOT request counter (binary, synchronised)
    input  logic        f_empty,
    output logic        f_pop,
    input  logic [31:0] f_rdata,
    output logic        hs_send,    // xpm_cdc_handshake source side
    input  logic        hs_rcv,
    output logic [95:0] hs_data,    // {UNDERFLOWS, DATA_ERRS, WORDS_R}
    output logic        err_flag    // sticky: DATA_ERRS or UNDERFLOWS non-zero
);
    localparam int SW = (SLOW_DIV > 1) ? $clog2(SLOW_DIV) : 1;

    logic clr;
    assign clr = rst_hard | flush;

    // ---- read control
    logic [SW-1:0] slow_cnt;
    logic          want;
    logic          v1, v2, err2, unf_ev;

    assign want   = ~slow | (slow_cnt == '0);
    assign f_pop  = want & ~f_empty & ~clr;
    // A pop with the FIFO empty: not reachable, f_pop already waits for not-empty.
    assign unf_ev = f_pop & f_empty;

    always_ff @(posedge clk) begin
        if (clr)                   slow_cnt <= '0;
        else if (f_pop && slow)    slow_cnt <= SW'(SLOW_DIV - 1);
        else if (slow_cnt != '0)   slow_cnt <= slow_cnt - 1'b1;
    end

    // ---- expected sequence
    logic        run_q, restart;
    logic [30:0] ps, ps_n, seed_n;
    logic [31:0] exp_w, exp_n, seed_w;
    logic        inj_pend, inj_apply;
    logic [1:0]  inj_seen, snap_seen;
    logic [31:0] data_x;
    logic        mism;

    p5_prbs31_word u_seed (.s_in(SEED), .s_out(seed_n), .word(seed_w));
    p5_prbs31_word u_next (.s_in(ps),   .s_out(ps_n),   .word(exp_n));

    assign restart   = run & ~run_q;                       // RUN 0 to 1 restarts the sequence
    assign inj_apply = v1 & run & inj_pend;                // INJECT acts on a word checked with RUN 1
    assign data_x    = f_rdata ^ {31'b0, inj_apply};
    assign mism      = (data_x != exp_w);

    always_ff @(posedge clk) begin
        run_q <= run & ~rst_hard;
        if (clr | restart) begin
            ps    <= seed_n;
            exp_w <= seed_w;
        end else if (v1) begin
            ps    <= ps_n;
            exp_w <= exp_n;
        end
    end

    // ---- INJECT: a change of the request counter makes it pending; stays pending over CLEAR
    always_ff @(posedge clk) begin
        inj_seen <= inj_cnt;
        if (rst_hard)                  inj_pend <= 1'b0;
        else if (inj_cnt != inj_seen)  inj_pend <= 1'b1;
        else if (inj_apply)            inj_pend <= 1'b0;
    end

    // ---- pipeline and counters
    logic [31:0] wr_cnt, err_cnt, unf_cnt;

    always_ff @(posedge clk) begin
        if (clr) begin
            v1       <= 1'b0;
            v2       <= 1'b0;
            err2     <= 1'b0;
            wr_cnt   <= '0;
            err_cnt  <= '0;
            unf_cnt  <= '0;
            err_flag <= 1'b0;
        end else begin
            v1   <= f_pop;
            v2   <= v1;
            err2 <= v1 & mism;
            if (v2)     wr_cnt  <= wr_cnt + 1'b1;
            if (err2)   err_cnt <= err_cnt + 1'b1;
            if (unf_ev) unf_cnt <= unf_cnt + 1'b1;
            if (err2 | unf_ev) err_flag <= 1'b1;
        end
    end

    // ---- SNAPSHOT: a change of the request counter sends the counters across by handshake
    typedef enum logic [1:0] {S_IDLE = 2'd0, S_WAIT = 2'd1, S_DROP = 2'd2} snap_t;
    snap_t st;

    always_ff @(posedge clk) begin
        if (rst_hard) begin
            st        <= S_IDLE;
            hs_send   <= 1'b0;
            snap_seen <= snap_cnt;
        end else begin
            case (st)
                S_IDLE: begin
                    if (snap_cnt != snap_seen) begin
                        snap_seen <= snap_cnt;
                        hs_data   <= {unf_cnt, err_cnt, wr_cnt};
                        hs_send   <= 1'b1;
                        st        <= S_WAIT;
                    end
                end
                S_WAIT: begin
                    if (hs_rcv) begin
                        hs_send <= 1'b0;
                        st      <= S_DROP;
                    end
                end
                S_DROP: begin
                    if (!hs_rcv) st <= S_IDLE;
                end
                default: st <= S_IDLE;
            endcase
        end
    end
endmodule
