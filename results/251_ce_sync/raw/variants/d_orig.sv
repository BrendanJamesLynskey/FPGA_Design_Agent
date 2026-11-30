// ce_sync: a level synchroniser whose flip-flops are clock-enabled once every M destination clocks (brief 251; the owner's own practice,
// not an AMD macro: xpm_cdc_single has no clock enable). STAGES flip-flops in series, all enabled together by one free-running divide-by-M
// enable, so each stage has M destination clock periods to settle instead of one: it trades latency for MTBF.
//
// Contract (read DATASHEET.md before use):
//   * d is a LEVEL (or a set of independent levels, W bits each synchronised on its own). It must stay stable for at least
//     M x (STAGES + 1) destination clocks; a pulse shorter than M clocks can be missed. Never use it for a single-cycle pulse, and
//     never for a bus whose bits must be seen together (use a handshake or Gray code around it).
//   * q follows d STAGES x M clocks late at most: after d changes, q shows the new value between (STAGES - 1) x M + 1 and STAGES x M
//     destination clocks later (the sampling phase of the free-running enable decides where in that range).
//   * No reset input: the registers are loaded with INIT (and the counter with 0) at configuration, like every resetless register in the
//     library (reset model: reprogram). The enable phase is therefore not related to anything outside this block.
//   * Timing: stage-to-stage paths are multicycle paths of M (setup M, hold M - 1), written by this block's own constraints
//     (constraints/ce_sync.tcl). Without them the tools time one clock and the settling time they report is one period, not M.
// ASYNC_REG makes the tools place the stages together and lets report_synchronizer_mtbf find the chain; DONT_TOUCH keeps every stage
// (synthesis may not merge or retime them).
module ce_sync #(
    parameter int W      = 1,          // bits, each synchronised on its own
    parameter int STAGES = 2,          // flip-flops in the chain (2 to 8)
    parameter int M      = 2,          // enable period in destination clocks (1 to 16; 1 is an ordinary synchroniser)
    parameter int INIT   = 0           // the value of every stage at configuration (its low W bits; 0 to 2^31-1)
) (
    input  logic         dst_clk,
    input  logic [W-1:0] d,            // asynchronous to dst_clk: a level, stable for M x (STAGES + 1) dst_clk
    output logic [W-1:0] q             // d, synchronised to dst_clk
);
    initial begin
        if (W < 1 || W > 64)           $error("ce_sync: W %0d is outside 1..64", W);
        if (STAGES < 2 || STAGES > 8)  $error("ce_sync: STAGES %0d is outside 2..8", STAGES);
        if (M < 1 || M > 16)           $error("ce_sync: M %0d is outside 1..16", M);
        if (INIT < 0)                  $error("ce_sync: INIT %0d is negative", INIT);
    end

    // the free-running enable: high in one clock in every M
    localparam int CW = (M > 1) ? $clog2(M) : 1;
    (* DONT_TOUCH = "TRUE" *) logic [CW-1:0] cnt = '0;
    logic en;
    assign en = (cnt == CW'(M - 1));
    always_ff @(posedge dst_clk) cnt <= en ? '0 : cnt + 1'b1;

    // the chain: stage 0 samples d, every stage moves on the same enable. CE_SYNC_M carries M to the block's constraints.
    logic [W-1:0] chain [STAGES];
    for (genvar i = 0; i < STAGES; i++) begin : gen_stage
        (* ASYNC_REG = "TRUE", DONT_TOUCH = "TRUE", CE_SYNC_M = M *) logic [W-1:0] st = W'(INIT);
        if (i == 0) begin : g_first
            always_ff @(posedge dst_clk) if (en) st <= d;
        end else begin : g_next
            always_ff @(posedge dst_clk) if (en) st <= chain[i-1];
        end
        assign chain[i] = st;
    end

    assign q = chain[STAGES-1];
endmodule
