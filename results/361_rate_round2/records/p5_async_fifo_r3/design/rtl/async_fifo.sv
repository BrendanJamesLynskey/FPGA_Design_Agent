// async_fifo: 2^AW words x DW bits, write clock wclk, read clock rclk, pointers cross in Gray code
// (xpm_cdc_gray: binary in, Gray across, binary out). Pointers are AW+1 bits (wrap bit).
// Full is seen from the write side (conservative: synchronised read pointer), empty from the read side.
// overflow / underflow are guard flags: a write while full / a read while empty (both ignored by the memory).
// The read data register follows the read pointer every clock: rdata one clock after rd_en is the popped word.
module async_fifo #(
    parameter int unsigned AW = 9,
    parameter int unsigned DW = 33
) (
    input  logic          wclk,
    input  logic          wrst,      // reset of the write domain (from reset_sync: asserts asynchronously, releases synchronously)
    input  logic          wr_en,
    input  logic [DW-1:0] wdata,
    output logic          full,
    output logic [AW:0]   occ,       // occupancy seen from the writer side, 0 .. 2^AW
    output logic          overflow,
    input  logic          rclk,
    input  logic          rrst,
    input  logic          rd_en,
    output logic [DW-1:0] rdata,
    output logic          empty,
    output logic          underflow
);
    localparam logic [AW:0] ONE = {{AW{1'b0}}, 1'b1};

    logic [DW-1:0] mem [0:(1<<AW)-1];
    logic [AW:0]   wptr, rptr;        // binary pointers, each in its own domain
    logic [AW:0]   rptr_w, wptr_r;    // the other side's pointer, synchronised
    logic [AW:0]   diff;
    logic          do_w, do_r;

    xpm_cdc_gray #(
        .DEST_SYNC_FF         (3),
        .INIT_SYNC_FF         (0),
        .REG_OUTPUT           (0),
        .SIM_ASSERT_CHK       (0),
        .SIM_LOSSLESS_GRAY_CHK(0),
        .WIDTH                (AW + 1)
    ) u_w2r (
        .src_clk     (wclk),
        .src_in_bin  (wptr),
        .dest_clk    (rclk),
        .dest_out_bin(wptr_r)
    );

    xpm_cdc_gray #(
        .DEST_SYNC_FF         (3),
        .INIT_SYNC_FF         (0),
        .REG_OUTPUT           (0),
        .SIM_ASSERT_CHK       (0),
        .SIM_LOSSLESS_GRAY_CHK(0),
        .WIDTH                (AW + 1)
    ) u_r2w (
        .src_clk     (rclk),
        .src_in_bin  (rptr),
        .dest_clk    (wclk),
        .dest_out_bin(rptr_w)
    );

    // ---- write side ----
    assign diff     = wptr - rptr_w;
    assign occ      = diff;
    assign full     = diff[AW];
    assign overflow = wr_en & full;
    assign do_w     = wr_en & ~full;

    always_ff @(posedge wclk) begin
        if (wrst) wptr <= '0;
        else if (do_w) wptr <= wptr + ONE;
    end

    always_ff @(posedge wclk) begin
        if (do_w) mem[wptr[AW-1:0]] <= wdata;
    end

    // ---- read side ----
    assign empty     = (wptr_r == rptr);
    assign underflow = rd_en & empty;
    assign do_r      = rd_en & ~empty;

    always_ff @(posedge rclk) begin
        if (rrst) rptr <= '0;
        else if (do_r) rptr <= rptr + ONE;
    end

    always_ff @(posedge rclk) begin
        rdata <= mem[rptr[AW-1:0]];
    end
endmodule
