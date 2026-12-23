// Port-only checker for p3_crc_engine_core (register port).
`include "v_macros.svh"
module p3_crc_engine_checker (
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
  logic re_d1 = 1'b0, re_d2 = 1'b0, re_d3 = 1'b0;
  always @(posedge clk) begin
    past_ok <= 1'b1;
    if (rst) seen_rst <= 1'b1;
    re_d1 <= h_re;
    re_d2 <= re_d1;
    re_d3 <= re_d2;
  end

  // req: REQ-31, REQ-30
  `V_SAME(A_rdata_hold, !h_re && !re_d1 && !re_d2 && !re_d3, h_rdata == $past(h_rdata))

  // req: REQ-14
  `V_COVER(C_push4_write, h_we && h_addr == 12'h014)
  // req: REQ-15
  `V_COVER(C_pushn_write, h_we && h_addr == 12'h018)
  // req: REQ-10
  `V_COVER(C_init_write, h_we && h_addr == 12'h010 && h_wdata[0])
  // req: REQ-06
  `V_COVER(C_push4_consecutive, h_we && h_addr == 12'h014 && $past(h_we) && $past(h_addr) == 12'h014)
  // req: REQ-20
  `V_COVER(C_init_after_push, h_we && h_addr == 12'h010 && h_wdata[0] && $past(h_we) && $past(h_addr) == 12'h014)
  // req: REQ-32
  `V_COVER(C_unmapped_read, h_re && h_addr[11:2] > 10'd10)
  // req: REQ-33
  `V_COVER(C_unmapped_write, h_we && h_addr[11:2] > 10'd10)
endmodule
