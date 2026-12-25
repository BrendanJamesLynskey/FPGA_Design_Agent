// Asynchronous FIFO, 2^AW words of DW bits, one block RAM (block "async_fifo" of architecture.yaml).
// Pointers have AW+1 bits; each is crossed to the other domain by xpm_cdc_gray (binary in, binary out).
// The writer sees its occupancy (w_ptr - synchronised r_ptr), which is never below the true fill.
// rdata is registered: a word popped at one rclk edge is on rdata after that edge.
module async_fifo #(
    parameter int AW = 9,
    parameter int DW = 32
) (
    input  logic          wclk,
    input  logic          wrst,     // synchronous, wclk
    input  logic          push,
    input  logic [DW-1:0] wdata,
    output logic [AW:0]   w_occ,
    input  logic          rclk,
    input  logic          rrst,     // synchronous, rclk
    input  logic          pop,      // only while r_empty is 0
    output logic [DW-1:0] rdata,
    output logic          r_empty
);
    logic [AW:0] w_ptr, r_ptr;
    logic [AW:0] w_ptr_r, r_ptr_w;   // pointers as seen in the other domain

    (* ram_style = "block" *) logic [DW-1:0] mem [0:(1<<AW)-1];

    always_ff @(posedge wclk) begin
        if (wrst)      w_ptr <= '0;
        else if (push) w_ptr <= w_ptr + 1'b1;
    end

    always_ff @(posedge wclk) begin
        if (push) mem[w_ptr[AW-1:0]] <= wdata;
    end

    always_ff @(posedge rclk) begin
        if (rrst)     r_ptr <= '0;
        else if (pop) r_ptr <= r_ptr + 1'b1;
    end

    // Read port: the oldest word is read every clock; a pop keeps it.
    always_ff @(posedge rclk) begin
        rdata <= mem[r_ptr[AW-1:0]];
    end

    xpm_cdc_gray #(
        .DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
        .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(AW+1)
    ) u_w2r (
        .src_clk(wclk), .src_in_bin(w_ptr), .dest_clk(rclk), .dest_out_bin(w_ptr_r)
    );

    xpm_cdc_gray #(
        .DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(1),
        .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(AW+1)
    ) u_r2w (
        .src_clk(rclk), .src_in_bin(r_ptr), .dest_clk(wclk), .dest_out_bin(r_ptr_w)
    );

    assign w_occ   = w_ptr - r_ptr_w;
    assign r_empty = (r_ptr == w_ptr_r);
endmodule
