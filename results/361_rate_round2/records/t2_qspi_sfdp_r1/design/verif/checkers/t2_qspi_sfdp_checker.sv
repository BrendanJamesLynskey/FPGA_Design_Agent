// Port-only checker for t2_qspi_sfdp_top (properties through the v_macros.svh macros).
`include "v_macros.svh"

module t2_qspi_sfdp_checker (
    input wire clk,
    input wire csn,
    input wire dq0,
    input wire dq2,
    input wire dq3,
    input wire uart_tx
);
  // reprogram reset model: the design has no reset input
  wire rst = 1'b0;
  wire seen_rst = 1'b1;
  wire past_ok = 1'b1;

  `V_SAME(A_dq2_low, 1'b1, dq2 == 1'b0)   // req: REQ-04
  `V_SAME(A_dq3_high, 1'b1, dq3 == 1'b1)  // req: REQ-05

  `V_COVER(C_csn_low, csn == 1'b0)                              // req: REQ-01
  `V_COVER(C_csn_high, csn == 1'b1)                             // req: REQ-01
  `V_COVER(C_csn_fall, $past(csn) == 1'b1 && csn == 1'b0)       // req: REQ-01
  `V_COVER(C_csn_rise, $past(csn) == 1'b0 && csn == 1'b1)       // req: REQ-01
  `V_COVER(C_uart_tx_active, uart_tx == 1'b0)                   // req: REQ-22
endmodule
