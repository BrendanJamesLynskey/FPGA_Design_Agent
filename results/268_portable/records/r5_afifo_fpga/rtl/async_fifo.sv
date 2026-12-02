// Two-clock FWFT FIFO. Gray pointers cross via xpm_cdc_gray (2 flops).
// full/empty are registered from the next pointer (as model.py). After each side's reset release
// its flag is held pessimistic (empty high / full high) for a few own-clock cycles so stale
// synchroniser contents from before the other side's reset flush out.
// Repair: empty is also held high while the write side is in reset (a registered wr-reset level,
// crossed with the same 2-flop path as the write pointer), so a slow wr_clk reset cannot leave a
// stale write pointer visible to the read side after rd_rst has been released.
// Repair 2: xpm_cdc_gray needs WIDTH >= 2, so the reset level crosses as the 2-bit value {x,x}
// (Gray of 2'b00 is 00, of 2'b11 is 10: one bit changes, so it is safe).
module async_fifo #(
  parameter int WIDTH = 8,
  parameter int DEPTH = 8
) (
  input  logic             wr_clk,
  input  logic             wr_rst,
  input  logic             wr_en,
  input  logic [WIDTH-1:0] wr_data,
  output logic             full,
  input  logic             rd_clk,
  input  logic             rd_rst,
  input  logic             rd_en,
  output logic [WIDTH-1:0] rd_data,
  output logic             empty
);
  localparam int AW = $clog2(DEPTH);

  if (DEPTH < 4 || (DEPTH & (DEPTH - 1)) != 0) begin : g_bad_depth
    $error("DEPTH must be a power of two >= 4");
  end

  logic [AW:0] wptr, rptr;          // binary pointers, one extra bit
  logic [AW:0] rptr_in_wr, wptr_in_rd;
  logic [WIDTH-1:0] mem [DEPTH];
  logic [1:0] whold;                // wr-side post-reset hold-off
  logic [2:0] rhold;                // rd-side post-reset hold-off
  logic full_r, empty_r;
  logic wr_inrst;
  /* verilator lint_off UNUSEDSIGNAL */
  logic [1:0] wr_inrst_in_rd2;
  /* verilator lint_on UNUSEDSIGNAL */
  logic wr_inrst_in_rd;

  logic do_wr, do_rd;
  logic [AW:0] wptr_nx, rptr_nx;
  assign do_wr   = wr_en && !full_r;
  assign do_rd   = rd_en && !empty_r;
  assign wptr_nx = do_wr ? wptr + 1'b1 : wptr;
  assign rptr_nx = do_rd ? rptr + 1'b1 : rptr;
  assign full    = full_r;
  assign empty   = empty_r;

  always_ff @(posedge wr_clk) begin
    wr_inrst <= wr_rst;
    if (wr_rst) begin
      wptr   <= '0;
      whold  <= 2'd3;
      full_r <= 1'b1;
    end else begin
      if (whold != 2'd0) whold <= whold - 2'd1;
      wptr   <= wptr_nx;
      full_r <= (whold > 2'd1) || ((wptr_nx - rptr_in_wr) == (AW+1)'(DEPTH));
    end
  end

  always_ff @(posedge wr_clk) begin
    if (do_wr) mem[wptr[AW-1:0]] <= wr_data;
  end

  always_ff @(posedge rd_clk) begin
    if (rd_rst) begin
      rptr    <= '0;
      rhold   <= 3'd6;
      empty_r <= 1'b1;
    end else begin
      if (rhold != 3'd0) rhold <= rhold - 3'd1;
      rptr    <= rptr_nx;
      empty_r <= (rhold > 3'd1) || wr_inrst_in_rd || (rptr_nx == wptr_in_rd);
    end
  end

  assign rd_data = mem[rptr[AW-1:0]];

  xpm_cdc_gray #(
    .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .REG_OUTPUT(0),
    .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(AW+1)
  ) u_sync_wr2rd (
    .src_clk(wr_clk), .src_in_bin(wptr),
    .dest_clk(rd_clk), .dest_out_bin(wptr_in_rd)
  );

  // reset level, both bits equal (see header); only bit 0 is used
  xpm_cdc_gray #(
    .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .REG_OUTPUT(0),
    .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(2)
  ) u_sync_wrrst2rd (
    .src_clk(wr_clk), .src_in_bin({wr_inrst, wr_inrst}),
    .dest_clk(rd_clk), .dest_out_bin(wr_inrst_in_rd2)
  );
  assign wr_inrst_in_rd = wr_inrst_in_rd2[0];

  xpm_cdc_gray #(
    .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .REG_OUTPUT(0),
    .SIM_ASSERT_CHK(0), .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(AW+1)
  ) u_sync_rd2wr (
    .src_clk(rd_clk), .src_in_bin(rptr),
    .dest_clk(wr_clk), .dest_out_bin(rptr_in_wr)
  );
endmodule
