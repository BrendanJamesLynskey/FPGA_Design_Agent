// Port-only checker for the register core; bound in p2_mem_march_bind.sv.
`include "v_macros.svh"

module p2_mem_march_checker (
    input logic        clk,
    input logic        rst,
    input logic        h_we,
    input logic        h_re,
    input logic [11:0] h_addr,
    input logic [31:0] h_wdata,
    input logic [31:0] h_rdata,
    input logic [1:0]  led
);
  logic seen_rst = 1'b0;
  logic past_ok  = 1'b0;
  logic re_q1 = 1'b0, re_q2 = 1'b0;
  logic [31:0] rdata_q = 32'd0;

  always @(posedge clk) begin
    past_ok <= 1'b1;
    if (rst) seen_rst <= 1'b1;
    re_q1   <= h_re;
    re_q2   <= re_q1;
    rdata_q <= h_rdata;
  end

  // h_rdata holds from 3 clocks after an h_re until the next h_re
  `V_SAME(A_rdata_hold, !h_re && !re_q1 && !re_q2, h_rdata == rdata_q) // req: REQ-09, REQ-08
  // the two LEDs are never undriven values: not both asserted together with a fresh read strobe is not claimed

  `V_COVER(C_read_strobe, h_re) // req: REQ-08
  `V_COVER(C_write_strobe, h_we) // req: REQ-07
  `V_COVER(C_led_busy, led[0]) // req: REQ-41
  `V_COVER(C_led_done, led[1]) // req: REQ-42
  `V_COVER(C_read_hold, !h_re && !re_q1 && !re_q2 && re_q2 == 1'b0 && h_rdata != 32'd0) // req: REQ-09
endmodule
