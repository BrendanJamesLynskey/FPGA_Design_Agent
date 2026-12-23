// Port-level checker bound to p1_clkmeter_core (Verilator/xsim; Icarus compiles the macros to nothing).
`include "v_macros.svh"

module p1_clkmeter_checker (
    input logic        clk,
    input logic        h_we,
    input logic        h_re,
    input logic [11:0] h_addr,
    input logic [31:0] h_rdata,
    input logic [1:0]  led,
    input logic        sfp_tx_disable
);
  logic       rst;
  logic       seen_rst;
  logic [1:0] n;
  assign rst = 1'b0;
  initial begin
    seen_rst = 1'b0;
    n        = 2'd0;
  end
  always @(posedge clk) begin
    if (n != 2'd3) n <= n + 2'd1;
    else seen_rst <= 1'b1;
  end

  `V_SAME(A_sfp_tx_disable_high, 1'b1, sfp_tx_disable) // req: REQ-31

  `V_COVER(C_h_we_seen, h_we) // req: REQ-23
  `V_COVER(C_h_re_seen, h_re) // req: REQ-24
  `V_COVER(C_unmapped_read, h_re && (h_addr[11:2] > 10'd9)) // req: REQ-25
  `V_COVER(C_led0_high, led[0]) // req: REQ-16
  `V_COVER(C_led1_high, led[1]) // req: REQ-17
  `V_COVER(C_rdata_nonzero, h_rdata != 32'd0) // req: REQ-24
endmodule

bind p1_clkmeter_core p1_clkmeter_checker u_p1_clkmeter_checker (
    .clk(clk),
    .h_we(h_we),
    .h_re(h_re),
    .h_addr(h_addr),
    .h_rdata(h_rdata),
    .led(led),
    .sfp_tx_disable(sfp_tx_disable)
);
