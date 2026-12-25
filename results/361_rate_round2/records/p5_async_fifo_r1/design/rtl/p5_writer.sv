// p5_writer: clk_25 domain. One PRBS-31 word per clock while go and the FIFO is not full.
// Counters WORDS_W, OVERFLOWS, STALL_W, OCC_MAX live here (OCC_MAX is the occupancy seen from the
// writer side: write pointer minus the synchronised read pointer, so it never undercounts).
module p5_writer #(
    parameter int FIFO_DEPTH = 512,
    parameter int DATA_WIDTH = 32,
    parameter logic [30:0] PRBS_SEED = 31'h7FFFFFFF,
    parameter int COUNTER_WIDTH = 32
) (
    input  logic                           clk,
    input  logic                           rst,
    input  logic                           go,      // RUN and not held off by CLEAR / reset hold
    input  logic                           clr,     // restart pointer, sequence and counters
    input  logic [$clog2(FIFO_DEPTH):0]    rptr_s,  // read pointer, synchronised to clk
    output logic [$clog2(FIFO_DEPTH):0]    wptr,
    output logic                           mem_we,
    output logic [$clog2(FIFO_DEPTH)-1:0]  mem_addr,
    output logic [DATA_WIDTH-1:0]          mem_data,
    output logic [COUNTER_WIDTH-1:0]       words_w,
    output logic [COUNTER_WIDTH-1:0]       overflows,
    output logic [COUNTER_WIDTH-1:0]       stall_w,
    output logic [COUNTER_WIDTH-1:0]       occ_max
);
    localparam int AW = $clog2(FIFO_DEPTH);
    localparam int PW = AW + 1;
    localparam int CW = COUNTER_WIDTH;

    logic [30:0] pstate;
    logic [30:0] pnext;

    prbs31_step #(.W(DATA_WIDTH)) u_step (.s(pstate), .s_next(pnext), .word(mem_data));

    logic [PW-1:0] occ;
    logic [PW-1:0] occ_n;
    logic          full;
    logic          fire;
    logic          stall_ev;
    logic          ovf_ev;

    assign occ      = wptr - rptr_s;
    assign occ_n    = occ + PW'(1);
    assign full     = occ[AW];                       // occupancy has reached FIFO_DEPTH
    assign fire     = go && !full;
    assign stall_ev = go && full;
    assign ovf_ev   = go && full && (|occ[AW-1:0]);  // pointer order violated: a write while over-full
    assign mem_we   = fire;
    assign mem_addr = wptr[AW-1:0];

    always_ff @(posedge clk) begin
        if (rst || clr) begin
            wptr      <= '0;
            pstate    <= PRBS_SEED;
            words_w   <= '0;
            overflows <= '0;
            stall_w   <= '0;
            occ_max   <= '0;
        end else begin
            if (fire) begin
                wptr    <= wptr + PW'(1);
                pstate  <= pnext;
                words_w <= words_w + CW'(1);
                if (CW'(occ_n) > occ_max) occ_max <= CW'(occ_n);
            end
            if (stall_ev) stall_w   <= stall_w + CW'(1);
            if (ovf_ev)   overflows <= overflows + CW'(1);
        end
    end
endmodule
