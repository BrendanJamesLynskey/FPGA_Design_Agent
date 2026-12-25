`include "v_macros.svh"
// Port-only checker for the register port of p4_fir_dsp_core.
module p4_fir_dsp_checker (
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
  logic past_ok = 1'b0;
  always @(posedge clk) begin
    past_ok <= 1'b1;
    if (rst) seen_rst <= 1'b1;
  end

  // h_rdata holds until three clocks after the last h_re
  `V_SAME(A_rdata_hold, (!h_re && !$past(h_re, 1) && !$past(h_re, 2)), (h_rdata == $past(h_rdata))) // req: REQ-29

  `V_COVER(C_write_scratch, h_we && h_addr == 12'h008)      // req: REQ-34
  `V_COVER(C_read_id, h_re && h_addr == 12'h000)            // req: REQ-32
  `V_COVER(C_run, h_we && h_addr == 12'h010 && h_wdata[1])  // req: REQ-15
  `V_COVER(C_clear, h_we && h_addr == 12'h010 && h_wdata[0])// req: REQ-12
  `V_COVER(C_push, h_we && h_addr == 12'h014)               // req: REQ-17
  `V_COVER(C_pop, h_re && h_addr == 12'h018)                // req: REQ-19
  `V_COVER(C_status_read, h_re && h_addr == 12'h01C)        // req: REQ-21
  `V_COVER(C_unmapped_read, h_re && h_addr == 12'h02C)      // req: REQ-30
  `V_COVER(C_unmapped_write, h_we && h_addr == 12'h02C)     // req: REQ-31
  `V_COVER(C_led_busy, led[0])                              // req: REQ-36
  `V_COVER(C_led_outne, led[1])                             // req: REQ-36
endmodule
