// async_fifo: two-clock first-word-fall-through FIFO, gray pointers, sync active-high resets.
// Wrapper ports: wr_clk/wr_rst/wr_en/wr_data/full (write domain),
//                rd_clk/rd_rst/rd_en/rd_data/empty (read domain). DEPTH power of two >= 4.
// Reset style: synchronous, one per domain; both must be asserted >= 2 cycles.
// Structure only: single-clock controllers, two gray_sync crossings, one memory.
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
  localparam int PTR_W = $clog2(DEPTH);

  logic [PTR_W:0]   wgray, rgray, rgray_wsync, wgray_rsync;
  logic [PTR_W-1:0] waddr, raddr;
  logic             wr_go;

  fifo_wr_ctrl #(.PTR_W(PTR_W)) u_wr (
      .clk       (wr_clk),
      .rst       (wr_rst),
      .wr_en     (wr_en),
      .rgray_sync(rgray_wsync),
      .full      (full),
      .wr_go     (wr_go),
      .waddr     (waddr),
      .wgray     (wgray)
  );

  fifo_rd_ctrl #(.PTR_W(PTR_W)) u_rd (
      .clk       (rd_clk),
      .rst       (rd_rst),
      .rd_en     (rd_en),
      .wgray_sync(wgray_rsync),
      .empty     (empty),
      .raddr     (raddr),
      .rgray     (rgray)
  );

  gray_sync #(.W(PTR_W + 1)) u_rptr_sync (
      .clk  (wr_clk),
      .d_in (rgray),
      .q_out(rgray_wsync)
  );

  gray_sync #(.W(PTR_W + 1)) u_wptr_sync (
      .clk  (rd_clk),
      .d_in (wgray),
      .q_out(wgray_rsync)
  );

  fifo_mem #(.WIDTH(WIDTH), .DEPTH(DEPTH)) u_mem (
      .clk  (wr_clk),
      .we   (wr_go),
      .waddr(waddr),
      .wdata(wr_data),
      .raddr(raddr),
      .rdata(rd_data)
  );
endmodule
