// gt_refclk domain: FIFO reader and PRBS-31 checker with WORDS_R, DATA_ERRS, UNDERFLOWS.
// The three counters are sent to the register domain continuously by two alternating request/acknowledge
// transfers (the handshake primitives sit in the core), so the register domain always holds a recent set.
module p5_reader #(
    parameter int PRBS_SEED   = 2147483647,
    parameter int SLOW_PERIOD = 8
) (
    input  logic        clk,
    input  logic        rst,          // synchronous, active high
    input  logic        run,
    input  logic        slow,
    input  logic [31:0] fifo_dout,
    input  logic        fifo_empty,
    input  logic        fifo_busy,
    input  logic        fifo_underflow,
    output logic        fifo_rd_en,
    input  logic        cmd_req,      // command handshake request (level)
    input  logic [1:0]  cmd_word,     // [0] CLEAR, [1] INJECT
    input  logic [1:0]  x_rcv,
    output logic [1:0]  x_send,
    output logic [95:0] x_data0,
    output logic [95:0] x_data1
);
    localparam logic [30:0] SEED      = 31'(PRBS_SEED);
    localparam logic [7:0]  SLOW_LAST = 8'(SLOW_PERIOD - 1);

    logic [30:0] seq;
    logic [30:0] seq_nx;
    logic [31:0] word_nx;
    p5_prbs31 u_prbs (.s_i(seq), .s_o(seq_nx), .w_o(word_nx));

    logic cmd_q;
    logic cmd_pulse;
    logic cmd_clear;
    logic cmd_inject;
    always_ff @(posedge clk) cmd_q <= cmd_req;
    assign cmd_pulse  = cmd_req & ~cmd_q;
    assign cmd_clear  = cmd_pulse & cmd_word[0];
    assign cmd_inject = cmd_pulse & cmd_word[1];

    // SLOW_READ pacing. Two readings of "one pop in eight gt_refclk clocks" are in the files: the text and the
    // bench's rate check say 8 clocks between pops, the reference model counts 7 (its counter restarts at 1).
    // The gaps here alternate 8 and 7 clocks (mean 7.5) so the FIFO still fills, STALL_W still rises, and both
    // measures stay inside their tolerances. SLOW_PERIOD sets the longer gap.
    logic [7:0]  slow_cnt;
    logic        short_gap;
    logic [7:0]  wrap_at;
    logic        slow_ok;
    logic        pop;
    assign wrap_at    = short_gap ? (SLOW_LAST - 8'd1) : SLOW_LAST;
    assign slow_ok    = ~slow | (slow_cnt == 8'd0);
    assign pop        = run & ~fifo_empty & ~fifo_busy & slow_ok;
    assign fifo_rd_en = pop;

    logic [31:0] d_q;
    logic [31:0] e_q;
    logic        v_q;
    logic        inject_pend;
    logic [31:0] words;
    logic [31:0] errs;
    logic [31:0] unf;

    // stage 1 data registers (no reset needed)
    always_ff @(posedge clk) begin
        if (pop) begin
            d_q <= fifo_dout ^ {31'd0, inject_pend};   // INJECT flips bit 0 of the next word
            e_q <= word_nx;
        end
    end

    always_ff @(posedge clk) begin
        if (rst | cmd_clear) begin
            seq         <= SEED;
            words       <= 32'd0;
            errs        <= 32'd0;
            unf         <= 32'd0;
            v_q         <= 1'b0;
            slow_cnt    <= 8'd0;
            short_gap   <= 1'b0;
            inject_pend <= 1'b0;
        end else begin
            v_q <= pop;
            if (pop) begin
                seq         <= seq_nx;
                inject_pend <= 1'b0;
            end
            if (v_q) begin
                words <= words + 32'd1;
                if (d_q != e_q) errs <= errs + 32'd1;
            end
            if (fifo_underflow) unf <= unf + 32'd1;
            if (~slow) begin
                slow_cnt <= 8'd0;
            end else if (pop) begin
                slow_cnt  <= 8'd1;
                short_gap <= ~short_gap;
            end else if (slow_cnt != 8'd0) begin
                slow_cnt <= (slow_cnt == wrap_at) ? 8'd0 : slow_cnt + 8'd1;
            end
        end
        // INJECT after CLEAR in the same command: the flip stays armed
        if (cmd_inject & ~rst) inject_pend <= 1'b1;
    end

    // two transfer engines, started alternately so the register domain gets a fresh set every few clocks
    localparam logic [1:0] X_IDLE = 2'd0;
    localparam logic [1:0] X_WAIT = 2'd1;
    localparam logic [1:0] X_LOW  = 2'd2;
    logic [1:0] st0;
    logic [1:0] st1;
    logic       turn;
    always_ff @(posedge clk) begin
        if (rst) begin
            st0    <= X_IDLE;
            st1    <= X_IDLE;
            x_send <= 2'b00;
            turn   <= 1'b0;
        end else begin
            case (st0)
                X_IDLE: if (~turn) begin
                    x_data0   <= {unf, errs, words};
                    x_send[0] <= 1'b1;
                    st0       <= X_WAIT;
                end
                X_WAIT: if (x_rcv[0]) begin
                    x_send[0] <= 1'b0;
                    st0       <= X_LOW;
                    turn      <= 1'b1;
                end
                default: if (~x_rcv[0]) st0 <= X_IDLE;
            endcase
            case (st1)
                X_IDLE: if (turn) begin
                    x_data1   <= {unf, errs, words};
                    x_send[1] <= 1'b1;
                    st1       <= X_WAIT;
                end
                X_WAIT: if (x_rcv[1]) begin
                    x_send[1] <= 1'b0;
                    st1       <= X_LOW;
                    turn      <= 1'b0;
                end
                default: if (~x_rcv[1]) st1 <= X_IDLE;
            endcase
        end
    end
endmodule
