// Port-only checker for the register port of p5_async_fifo_core (clk domain).
`include "v_macros.svh"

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
  logic re_q1 = 1'b0, re_q2 = 1'b0;
  logic we_q1 = 1'b0, we_q2 = 1'b0;

  always @(posedge clk) begin
    if (rst) seen_rst <= 1'b1;
    past_ok <= 1'b1;
    re_q1 <= h_re;
    re_q2 <= re_q1;
    we_q1 <= h_we;
    we_q2 <= we_q1;
  end

  // h_rdata changes only as a consequence of an h_re in the two previous clocks
  `V_SAME(A_rdata_hold, (!re_q1 && !re_q2), (h_rdata == $past(h_rdata))) // req: REQ-50, REQ-24

  `V_COVER(C_read_pulse, h_re)                                   // req: REQ-24
  `V_COVER(C_write_pulse, h_we)                                  // req: REQ-23
  `V_COVER(C_read_after_write, (h_re && we_q2))                  // req: REQ-23
  `V_COVER(C_rdata_nonzero_held, (!re_q1 && !re_q2 && (h_rdata != 32'h0))) // req: REQ-50
  `V_COVER(C_reset_released, seen_rst)                           // req: REQ-54
endmodule
