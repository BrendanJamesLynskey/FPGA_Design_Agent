// clk_25 domain: PRBS-31 writer into the FIFO with WORDS_W, STALL_W, OVERFLOWS and OCC_MAX.
module p5_writer #(
    parameter int CW         = 10,
    parameter int DEPTH      = 512,
    parameter int PRBS_SEED  = 2147483647
) (
    input  logic          clk,
    input  logic          rst,       // synchronous, active high
    input  logic          run,
    input  logic          clr,       // restart counters and sequence
    input  logic          full,
    input  logic          busy,      // FIFO write side in reset
    input  logic          overflow,  // FIFO flag: a write arrived while full
    input  logic [CW-1:0] occ,       // FIFO fill seen from the write side
    output logic          wr_en,
    output logic [31:0]   din,
    output logic [31:0]   words,
    output logic [31:0]   stall,
    output logic [31:0]   ovf,
    output logic [CW-1:0] occ_max
);
    localparam logic [30:0]   SEED    = 31'(PRBS_SEED);
    localparam logic [CW-1:0] DEPTH_C = CW'(DEPTH);

    logic [30:0]   seq;
    logic [30:0]   seq_nx;
    logic          can;
    logic [CW-1:0] occ_c;

    p5_prbs31 u_prbs (.s_i(seq), .s_o(seq_nx), .w_o(din));

    assign can   = run & ~busy;
    assign wr_en = can & ~full;
    // OCC_MAX never reports more than the FIFO depth
    assign occ_c = (occ > DEPTH_C) ? DEPTH_C : occ;

    always_ff @(posedge clk) begin
        if (rst | clr) begin
            seq     <= SEED;
            words   <= 32'd0;
            stall   <= 32'd0;
            ovf     <= 32'd0;
            occ_max <= '0;
        end else begin
            if (wr_en) begin
                seq   <= seq_nx;
                words <= words + 32'd1;
            end
            if (can & full) stall <= stall + 32'd1;
            if (overflow)   ovf   <= ovf + 32'd1;
            if (can & (occ_c > occ_max)) occ_max <= occ_c;
        end
    end
endmodule
