// prbs_writer: clk_25 writer. While RUN is 1 and the FIFO is not full it produces one DW-bit PRBS-31 word per clock.
// The first word after RUN was 0 carries a start-of-sequence flag (bit DW of the FIFO word), so the reader restarts
// its own PRBS copy from the seed at exactly that word, whatever is still in the FIFO from an earlier run.
// RUN low: the writer stops at once and its sequence goes back to the seed (a RUN 0 to 1 restarts from the seed).
module prbs_writer #(
    parameter int unsigned AW   = 9,
    parameter int unsigned DW   = 32,
    parameter logic [30:0] SEED = 31'h7FFFFFFF
) (
    input  logic        clk,
    input  logic        rst,        // from reset_sync: asserts asynchronously, releases synchronously
    input  logic        run,
    input  logic        clr,        // CLEAR accepted (RUN was 0): zero the counters
    input  logic        full,
    input  logic [AW:0] occ,
    input  logic        overflow,
    output logic        wr_en,
    output logic [DW:0] wr_data,
    output logic [31:0] words_w,
    output logic [31:0] stall_w,
    output logic [31:0] ovf_w,
    output logic [31:0] occ_max
);
    logic [30:0]   st, st_n;
    logic [DW-1:0] word;
    logic          first;
    logic [31:0]   occ_after;

    prbs31_next #(.WIDTH(DW)) u_nx (.state_i(st), .state_o(st_n), .word_o(word));

    assign wr_en     = run & ~full;
    assign wr_data   = {first, word};
    // occupancy seen from the writer side right after this clock's write
    assign occ_after = {{(31-AW){1'b0}}, occ} + {31'd0, wr_en};

    always_ff @(posedge clk) begin
        if (rst) begin
            st      <= SEED;
            first   <= 1'b1;
            words_w <= '0;
            stall_w <= '0;
            ovf_w   <= '0;
            occ_max <= '0;
        end else begin
            if (!run) begin
                st    <= SEED;
                first <= 1'b1;
            end else if (wr_en) begin
                st    <= st_n;
                first <= 1'b0;
            end
            if (clr) begin
                words_w <= '0;
                stall_w <= '0;
                ovf_w   <= '0;
                occ_max <= '0;
            end else begin
                if (wr_en)        words_w <= words_w + 32'd1;
                if (run & full)   stall_w <= stall_w + 32'd1;
                if (overflow)     ovf_w   <= ovf_w + 32'd1;
                if (occ_after > occ_max) occ_max <= occ_after;
            end
        end
    end
endmodule
