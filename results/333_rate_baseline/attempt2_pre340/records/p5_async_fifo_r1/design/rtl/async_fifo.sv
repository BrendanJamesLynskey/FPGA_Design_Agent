// Asynchronous FIFO, DEPTH words, binary pointers crossed by xpm_cdc_gray (Gray inside, 2+ flop synchroniser).
// Flags are conservative: full is seen from the synchronised read pointer, empty from the synchronised write pointer.
// wr_clr / rd_clr restart the pointers (used with the producer and consumer stopped, see the core's hold-off).
module async_fifo #(
    parameter int DEPTH = 512,
    parameter int DW = 32,
    parameter int SYNC_STAGES = 2
) (
    input  logic                    clk_wr,
    input  logic                    rst_wr,
    input  logic                    wr_clr,
    input  logic                    wr_en,
    input  logic [DW-1:0]           wr_data,
    output logic [$clog2(DEPTH):0]  wr_fill,
    output logic                    wr_full,
    output logic                    wr_ovf,
    input  logic                    clk_rd,
    input  logic                    rst_rd,
    input  logic                    rd_clr,
    input  logic                    rd_en,
    output logic [DW-1:0]           rd_data,
    output logic                    rd_empty,
    output logic                    rd_und
);
    localparam int AW = $clog2(DEPTH);

    logic [AW:0] wptr;
    logic [AW:0] rptr;
    logic [AW:0] rptr_w;
    logic [AW:0] wptr_r;
    logic        wr_do;
    logic        rd_do;

    (* ram_style = "block" *) logic [DW-1:0] mem [0:DEPTH-1];

    // ---- write side (clk_wr)
    assign wr_fill = wptr - rptr_w;
    assign wr_full = wr_fill[AW];          // fill reached DEPTH (or a stale pointer: conservative)
    assign wr_do   = wr_en && !wr_full;
    assign wr_ovf  = wr_en && wr_full;     // a write while full is never issued by the core

    always_ff @(posedge clk_wr) begin
        if (rst_wr || wr_clr) wptr <= '0;
        else if (wr_do)       wptr <= wptr + 1'b1;
    end

    always_ff @(posedge clk_wr) begin
        if (wr_do) mem[wptr[AW-1:0]] <= wr_data;
    end

    // ---- read side (clk_rd)
    assign rd_empty = (rptr == wptr_r);
    assign rd_do    = rd_en && !rd_empty;
    assign rd_und   = rd_en && rd_empty;   // a read while empty is never issued by the core

    always_ff @(posedge clk_rd) begin
        if (rst_rd || rd_clr) rptr <= '0;
        else if (rd_do)       rptr <= rptr + 1'b1;
    end

    always_ff @(posedge clk_rd) begin
        if (rd_do) rd_data <= mem[rptr[AW-1:0]];
    end

    // ---- pointer crossings
    xpm_cdc_gray #(.DEST_SYNC_FF(SYNC_STAGES), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(AW + 1)) u_wptr_cdc (
        .src_clk(clk_wr), .src_in_bin(wptr), .dest_clk(clk_rd), .dest_out_bin(wptr_r));

    xpm_cdc_gray #(.DEST_SYNC_FF(SYNC_STAGES), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .SIM_ASSERT_CHK(1),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(AW + 1)) u_rptr_cdc (
        .src_clk(clk_rd), .src_in_bin(rptr), .dest_clk(clk_wr), .dest_out_bin(rptr_w));
endmodule
