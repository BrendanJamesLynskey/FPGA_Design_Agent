// Port-only checker for p6_glitchfree_mux_core (register port).
`include "v_macros.svh"

module p6_glitchfree_mux_checker (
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
  logic re_d1    = 1'b0;
  logic re_d2    = 1'b0;

  always @(posedge clk) begin
    past_ok <= 1'b1;
    if (rst) seen_rst <= 1'b1;
    re_d1 <= h_re;
    re_d2 <= re_d1;
  end

  // h_rdata holds until the next h_re (three clocks after an h_re it is stable)
  `V_NEXT(A_rdata_hold, !h_re && !re_d1 && !re_d2, h_rdata == $past(h_rdata)) // req: REQ-48, REQ-26

  `V_COVER(C_we_seen, h_we)                                  // req: REQ-25
  `V_COVER(C_re_seen, h_re)                                  // req: REQ-26
  `V_COVER(C_unmapped_re, h_re && (h_addr > 12'h038))        // req: REQ-27
  `V_COVER(C_unmapped_we, h_we && (h_addr > 12'h038))        // req: REQ-49
endmodule
