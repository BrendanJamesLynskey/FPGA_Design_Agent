// Reader (clk_rd): takes a word whenever the FIFO is not empty (one in DIV clocks with slow), compares it with its own
// PRBS-31 copy. A pending INJECT flips bit 0 of the next word checked (reading chosen: the flip is applied to the
// next word received while RUN is 1; a second INJECT while one is pending is ignored; clr and rst clear it).
module prbs_checker #(
    parameter int CW = 32,
    parameter logic [30:0] SEED = 31'h7FFFFFFF,
    parameter int DIV = 8,
    parameter int HOLD = 16
) (
    input  logic          clk,
    input  logic          rst,         // synchronous, active high
    input  logic          clr,         // CLEAR event (pulse in clk)
    input  logic          run,
    input  logic          slow,
    input  logic          inj_arm,     // INJECT event (pulse in clk)
    input  logic          fifo_empty,
    input  logic [31:0]   fifo_data,
    input  logic          fifo_und,
    output logic          fifo_rd,
    output logic [CW-1:0] wr_cnt,
    output logic [CW-1:0] err_cnt,
    output logic [CW-1:0] unf_cnt,
    output logic          err_flag
);
    localparam int HW = $clog2(HOLD + 1);
    localparam int DW = (DIV > 1) ? $clog2(DIV) : 1;

    logic [HW-1:0] hold;
    logic [DW-1:0] slow_cnt;
    logic          busy;
    logic          active;
    logic          allow;
    logic          chk_v;
    logic          pend;
    logic [30:0]   prbs_q;
    logic [30:0]   prbs_n;
    logic [31:0]   exp_word;
    logic [31:0]   got_word;

    prbs31_step u_step (.state_i(prbs_q), .state_o(prbs_n), .word_o(exp_word));

    assign busy     = |hold;
    assign active   = run && !busy;
    assign allow    = !slow || (slow_cnt == '0);
    assign fifo_rd  = active && allow && !fifo_empty;
    assign got_word = pend ? (fifo_data ^ 32'h1) : fifo_data;

    always_ff @(posedge clk) begin
        if (rst || clr) begin
            prbs_q   <= SEED;
            wr_cnt   <= '0;
            err_cnt  <= '0;
            unf_cnt  <= '0;
            err_flag <= 1'b0;
            pend     <= 1'b0;
            slow_cnt <= '0;
            chk_v    <= 1'b0;
            hold     <= HW'(HOLD);
        end else begin
            if (busy) hold <= hold - 1'b1;
            chk_v <= fifo_rd;
            if (active && slow) slow_cnt <= (slow_cnt == DW'(DIV - 1)) ? '0 : slow_cnt + 1'b1;
            if (fifo_und) begin
                unf_cnt  <= unf_cnt + 1'b1;
                err_flag <= 1'b1;
            end
            if (chk_v) begin
                prbs_q <= prbs_n;
                wr_cnt <= wr_cnt + 1'b1;
                if (got_word != exp_word) begin
                    err_cnt  <= err_cnt + 1'b1;
                    err_flag <= 1'b1;
                end
            end
            if (chk_v && pend) pend <= 1'b0;
            else if (inj_arm && !busy) pend <= 1'b1;
        end
    end
endmodule
