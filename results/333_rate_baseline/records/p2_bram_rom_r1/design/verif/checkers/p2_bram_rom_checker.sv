// Port-only checker for p2_bram_rom_core (register port).
`include "v_macros.svh"
`define P2_QUIET (!h_re && !$past(h_re, 1) && !$past(h_re, 2) && !$past(h_re, 3))
`define P2_RD3 ($past(h_re, 3) && !h_re && !$past(h_re, 1) && !$past(h_re, 2))
`define P2_UNMAPPED (($past(h_addr, 3) >> 2) == 12'd3 || ($past(h_addr, 3) >> 2) > 12'd12)
`define P2_IDADDR (($past(h_addr, 3) >> 2) == 12'd0)
module p2_bram_rom_checker (
    input logic        clk,
    input logic        rst,
    input logic        h_we,
    input logic        h_re,
    input logic [11:0] h_addr,
    input logic [31:0] h_wdata,
    input logic [31:0] h_rdata
);
  logic seen_rst = 1'b0;
  logic past_ok = 1'b0;
  always @(posedge clk) begin
    past_ok <= 1'b1;
    if (rst) seen_rst <= 1'b1;
  end

  `V_SAME(A_rdata_hold, `P2_QUIET, h_rdata == $past(h_rdata)) // req: REQ-39
  `V_SAME(A_unmapped_zero, `P2_RD3 && `P2_UNMAPPED, h_rdata == 32'd0) // req: REQ-40
  `V_SAME(A_id_value, `P2_RD3 && `P2_IDADDR, h_rdata == 32'h20920001) // req: REQ-43

  `V_COVER(C_write, h_we) // req: REQ-37
  `V_COVER(C_read, h_re) // req: REQ-38
  `V_COVER(C_unmapped_read, `P2_RD3 && `P2_UNMAPPED) // req: REQ-40
  `V_COVER(C_id_read, `P2_RD3 && `P2_IDADDR) // req: REQ-43
endmodule
