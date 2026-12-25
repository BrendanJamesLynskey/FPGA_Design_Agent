// Port-only checker for the register port of p5_async_fifo_core (clk domain).
module p5_async_fifo_checker (
    input logic        clk,
    input logic        rst,
    input logic        h_we,
    input logic        h_re,
    input logic [11:0] h_addr,
    input logic [31:0] h_wdata,
    input logic [31:0] h_rdata
);
  logic seen_rst = 1'b0;
  logic past_ok  = 1'b0;
  always @(posedge clk) begin
    if (rst) seen_rst <= 1'b1;
    past_ok <= 1'b1;
  end

`include "v_macros.svh"

  // h_rdata holds its value until the next h_re (changes only within 2 clocks after an h_re)
  `V_SAME(A_rdata_hold, (!h_re && !$past(h_re) && !$past(h_re, 2)), (h_rdata == $past(h_rdata))) // req: REQ-34b
  `V_COVER(C_write, h_we) // req: REQ-33
  `V_COVER(C_read, h_re) // req: REQ-34
  `V_COVER(C_snapshot_write, h_we && h_addr == 12'h030) // req: REQ-27b
endmodule

bind p5_async_fifo_core p5_async_fifo_checker u_p5_checker (
    .clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata)
);
