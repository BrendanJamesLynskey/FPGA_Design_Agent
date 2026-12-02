// fifo_rd_ctrl: read-domain pointer and empty flag (rd_clk only).
// wgray_sync must already be synchronised into rd_clk. Sync active-high reset.
module fifo_rd_ctrl #(
    parameter int PTR_W = 3
) (
    input  logic             clk,
    input  logic             rst,
    input  logic             rd_en,
    input  logic [PTR_W:0]   wgray_sync,
    output logic             empty,
    output logic [PTR_W-1:0] raddr,
    output logic [PTR_W:0]   rgray
);
  logic [PTR_W:0] rbin, rbin_n, rgray_n;
  logic           rd_go;

  assign rd_go   = rd_en & ~empty;
  assign rbin_n  = rbin + {{PTR_W{1'b0}}, rd_go};
  assign rgray_n = (rbin_n >> 1) ^ rbin_n;
  assign raddr   = rbin[PTR_W-1:0];

  always_ff @(posedge clk) begin
    if (rst) begin
      rbin  <= '0;
      rgray <= '0;
      empty <= 1'b1;
    end else begin
      rbin  <= rbin_n;
      rgray <= rgray_n;
      empty <= (rgray_n == wgray_sync);
    end
  end
endmodule
