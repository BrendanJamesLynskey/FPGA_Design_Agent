// Port-only checker for p3_crc_engine_core: covers the register-bus operations the bench relies on.
module p3_crc_checker (
    input logic        clk,
    input logic        h_we,
    input logic        h_re,
    input logic [11:0] h_addr
);
  wire  rst = 1'b0;
  logic seen_rst = 1'b1;
  logic past_ok = 1'b1;
`include "v_macros.svh"

  `V_COVER(C_push4_write, h_we && h_addr == 12'h014)  // req: REQ-06
  `V_COVER(C_pushn_write, h_we && h_addr == 12'h018)  // req: REQ-12
  `V_COVER(C_init_write, h_we && h_addr == 12'h010)  // req: REQ-09
  `V_COVER(C_reg_read, h_re)  // req: REQ-03
endmodule
