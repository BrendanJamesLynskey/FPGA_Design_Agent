// p5_reader: gt_refclk domain. Takes a word whenever the FIFO is not empty (one per clock, or one in
// SLOW_READ_DIV clocks with SLOW_READ), checks it against its own PRBS-31 copy.
// Reading does not depend on RUN: after RUN falls it keeps reading until the FIFO is empty.
// Counters WORDS_R, DATA_ERRS, UNDERFLOWS live here. All inputs from clk_25 are synchronised levels.
module p5_reader #(
    parameter int FIFO_DEPTH = 512,
    parameter int DATA_WIDTH = 32,
    parameter logic [30:0] PRBS_SEED = 31'h7FFFFFFF,
    parameter int SLOW_READ_DIV = 8,
    parameter int COUNTER_WIDTH = 32
) (
    input  logic                           clk,
    input  logic                           rst,
    input  logic                           slow,       // SLOW_READ level
    input  logic                           clr_req,    // CLEAR request level (four-phase with clr_done)
    input  logic                           inj_req,    // INJECT request level (four-phase with inj_ack)
    input  logic [$clog2(FIFO_DEPTH):0]    wptr_s,     // write pointer, synchronised to clk
    output logic [$clog2(FIFO_DEPTH):0]    rptr,
    output logic [$clog2(FIFO_DEPTH)-1:0]  mem_addr,
    input  logic [DATA_WIDTH-1:0]          mem_rdata,  // one clock after mem_addr
    output logic                           clr_done,
    output logic                           inj_ack,
    output logic                           err_flag,   // DATA_ERRS or UNDERFLOWS non-zero
    input  logic                           snap_req,   // command from clk_25 (handshake request)
    output logic [3*COUNTER_WIDTH-1:0]     snap_data,  // {WORDS_R, DATA_ERRS, UNDERFLOWS}
    output logic                           ret_send,
    input  logic                           ret_rcv
);
    localparam int AW = $clog2(FIFO_DEPTH);
    localparam int PW = AW + 1;
    localparam int CW = COUNTER_WIDTH;
    localparam int SW = (SLOW_READ_DIV > 1) ? $clog2(SLOW_READ_DIV) : 1;

    logic [CW-1:0] words_r;
    logic [CW-1:0] data_errs;
    logic [CW-1:0] underflows;

    logic [30:0]          rexp;
    logic [30:0]          rexp_n;
    logic [DATA_WIDTH-1:0] exp_word;
    prbs31_step #(.W(DATA_WIDTH)) u_step (.s(rexp), .s_next(rexp_n), .word(exp_word));

    logic [PW-1:0] occ;
    logic          occ_nz;
    logic          occ_bad;
    assign occ     = wptr_s - rptr;
    assign occ_nz  = |occ;
    assign occ_bad = occ > PW'(FIFO_DEPTH);   // read pointer ahead of the write pointer: impossible

    logic [SW-1:0] slow_cnt;
    logic          flush;
    logic          v1;
    logic          slot;
    logic          clr_start;
    logic          fire;
    logic          under_ev;
    logic          inj_now;
    logic [DATA_WIDTH-1:0] word;

    assign slot      = !slow || (slow_cnt == '0);
    assign clr_start = clr_req && !clr_done && !flush;
    assign fire      = slot && !flush && !clr_start && occ_nz && !occ_bad;
    assign under_ev  = slot && !flush && !clr_start && occ_bad;
    assign inj_now   = inj_req && !inj_ack;
    // INJECT flips bit 0 of the next received word, before the check
    assign word      = mem_rdata ^ {{(DATA_WIDTH-1){1'b0}}, inj_now};
    assign mem_addr  = rptr[AW-1:0];

    // ---- snapshot return FSM ----
    logic        snap_req_q;
    logic        snap_pend;
    logic [1:0]  ret_st;

    always_ff @(posedge clk) begin
        if (rst) begin
            slow_cnt   <= '0;
            flush      <= 1'b0;
            v1         <= 1'b0;
            rptr       <= '0;
            rexp       <= PRBS_SEED;
            words_r    <= '0;
            data_errs  <= '0;
            underflows <= '0;
            clr_done   <= 1'b0;
            inj_ack    <= 1'b0;
            err_flag   <= 1'b0;
            snap_req_q <= 1'b0;
            snap_pend  <= 1'b0;
            ret_st     <= 2'd0;
            ret_send   <= 1'b0;
            snap_data  <= '0;
        end else begin
            if (slow_cnt == SW'(SLOW_READ_DIV - 1)) slow_cnt <= '0;
            else                                    slow_cnt <= slow_cnt + SW'(1);

            v1 <= fire;
            if (fire) rptr <= rptr + PW'(1);
            if (v1) begin
                rexp      <= rexp_n;
                words_r   <= words_r + CW'(1);
                if (word != exp_word) data_errs <= data_errs + CW'(1);
                if (inj_now) inj_ack <= 1'b1;
            end
            if (under_ev) underflows <= underflows + CW'(1);
            err_flag <= (data_errs != '0) || (underflows != '0);
            if (!inj_req) inj_ack <= 1'b0;

            // CLEAR: empty the FIFO (read pointer to 0), restart the sequence and the counters, then wait
            // until the write pointer seen here is 0 (the writer restarted first) before reading again
            if (clr_start) begin
                flush      <= 1'b1;
                rptr       <= '0;
                rexp       <= PRBS_SEED;
                words_r    <= '0;
                data_errs  <= '0;
                underflows <= '0;
                v1         <= 1'b0;
            end else if (flush && (wptr_s == '0)) begin
                flush    <= 1'b0;
                clr_done <= 1'b1;
            end
            if (!clr_req) clr_done <= 1'b0;

            // snapshot: capture the counters when the request is seen, return them by handshake
            snap_req_q <= snap_req;
            case (ret_st)
                2'd0: if (snap_pend && !ret_rcv) begin
                    snap_data <= {words_r, data_errs, underflows};
                    ret_send  <= 1'b1;
                    snap_pend <= 1'b0;
                    ret_st    <= 2'd1;
                end
                2'd1: if (ret_rcv) begin
                    ret_send <= 1'b0;
                    ret_st   <= 2'd2;
                end
                2'd2: if (!ret_rcv) ret_st <= 2'd0;
                default: ret_st <= 2'd0;
            endcase
            if (snap_req && !snap_req_q) snap_pend <= 1'b1;
        end
    end
endmodule
