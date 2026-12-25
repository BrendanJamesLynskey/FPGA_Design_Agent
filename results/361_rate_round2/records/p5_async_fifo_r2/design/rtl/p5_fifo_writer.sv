// Writer, clk_c3 domain. While run is 1 it writes one PRBS-31 word on every clock in which the FIFO is not full.
// When the FIFO is full the word is held, the sequence does not advance and c_stall counts one.
module p5_fifo_writer #(
    parameter logic [30:0] SEED = 31'h7FFFFFFF,
    parameter int          AW   = 9
) (
    input  logic        clk,
    input  logic        rst,      // synchronous: hard reset or the CLEAR flush window
    input  logic        hold,     // CLEAR flush window: no write, nothing counted
    input  logic        run,
    input  logic        start,    // CTRL write RUN 0 to 1 (same edge as run rises): restart from SEED
    input  logic [AW:0] f_occ,    // writer's view of the FIFO fill
    output logic        f_push,
    output logic [31:0] f_wdata,
    output logic [31:0] c_words,
    output logic [31:0] c_stall,
    output logic [31:0] c_ovf,
    output logic [31:0] c_occ
);
    localparam int DEPTH = 1 << AW;

    logic [30:0] wseq, wseq_n;
    logic        full, want, stall_ev, ovf_ev;
    logic [AW:0] occ_after, occ_hi;

    p5_prbs31_word u_prbs (.s_in(wseq), .s_out(wseq_n), .word(f_wdata));

    assign full      = (f_occ == (AW+1)'(DEPTH));
    assign want      = run & ~hold & ~rst;
    assign f_push    = want & ~full;
    assign stall_ev  = want & full;
    // A write with the FIFO full: not reachable, f_push already waits for not-full.
    assign ovf_ev    = f_push & full;
    assign occ_after = f_occ + (AW+1)'(f_push);

    always_ff @(posedge clk) begin
        if (rst) begin
            wseq    <= SEED;
            c_words <= '0;
            c_stall <= '0;
            c_ovf   <= '0;
            occ_hi  <= '0;
        end else begin
            if (start)       wseq <= SEED;
            else if (f_push) wseq <= wseq_n;
            if (f_push)   c_words <= c_words + 1'b1;
            if (stall_ev) c_stall <= c_stall + 1'b1;
            if (ovf_ev)   c_ovf   <= c_ovf + 1'b1;
            // OCC_MAX: highest fill the writer has seen since CLEAR (read pointer is late, so never low)
            if (occ_after > occ_hi) occ_hi <= occ_after;
        end
    end

    assign c_occ = 32'(occ_hi);
endmodule
