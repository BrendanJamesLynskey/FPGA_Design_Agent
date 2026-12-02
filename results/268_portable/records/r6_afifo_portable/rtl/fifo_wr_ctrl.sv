// fifo_wr_ctrl: write-domain pointer and full flag (wr_clk only).
// rgray_sync must already be synchronised into wr_clk. Sync active-high reset.
module fifo_wr_ctrl #(
    parameter int PTR_W = 3
) (
    input  logic             clk,
    input  logic             rst,
    input  logic             wr_en,
    input  logic [PTR_W:0]   rgray_sync,
    output logic             full,
    output logic             wr_go,
    output logic [PTR_W-1:0] waddr,
    output logic [PTR_W:0]   wgray
);
  logic [PTR_W:0] wbin, wbin_n, wgray_n;

  assign wr_go   = wr_en & ~full;
  assign wbin_n  = wbin + {{PTR_W{1'b0}}, wr_go};
  assign wgray_n = (wbin_n >> 1) ^ wbin_n;
  assign waddr   = wbin[PTR_W-1:0];

  always_ff @(posedge clk) begin
    if (rst) begin
      wbin  <= '0;
      wgray <= '0;
      full  <= 1'b0;
    end else begin
      wbin  <= wbin_n;
      wgray <= wgray_n;
      full  <= (wgray_n == {~rgray_sync[PTR_W:PTR_W-1], rgray_sync[PTR_W-2:0]});
    end
  end
endmodule
