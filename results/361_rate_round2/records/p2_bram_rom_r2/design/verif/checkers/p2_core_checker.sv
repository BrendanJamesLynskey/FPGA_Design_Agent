// Port-only checker for p2_bram_rom_core (bound by p2_core_bind.sv).
`include "v_macros.svh"

module p2_core_checker (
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

  // ID read: h_rdata shows the design ID 3 clocks after the h_re clock when no other read follows
  `V_SAME(A_ID_READ, $past(h_re && h_addr == 12'h000, 3) && !$past(h_re, 2) && !$past(h_re, 1) && !h_re, h_rdata == 32'h20920001) // req: REQ-23, REQ-21

  // unmapped read: zero
  `V_SAME(A_UNMAPPED_READ, $past(h_re && h_addr >= 12'h034, 3) && !$past(h_re, 2) && !$past(h_re, 1) && !h_re, h_rdata == 32'h0) // req: REQ-22, REQ-21

  // h_rdata holds while no read is in flight
  `V_SAME(A_RDATA_HOLD, !h_re && !$past(h_re, 1) && !$past(h_re, 2) && !$past(h_re, 3) && !$past(h_re, 4), h_rdata == $past(h_rdata)) // req: REQ-21b

  `V_COVER(C_READ_ID, h_re && h_addr == 12'h000) // req: REQ-23
  `V_COVER(C_WRITE_SCRATCH, h_we && h_addr == 12'h008) // req: REQ-25
  `V_COVER(C_READ_UNMAPPED, h_re && h_addr >= 12'h034) // req: REQ-22
  `V_COVER(C_WRITE_UNMAPPED, h_we && h_addr >= 12'h034) // req: REQ-22b
  `V_COVER(C_ROM_READ, h_re && h_addr == 12'h014) // req: REQ-04
  `V_COVER(C_RAM_READ, h_re && h_addr == 12'h018) // req: REQ-06b
  `V_COVER(C_RAM_WRITE, h_we && h_addr == 12'h018) // req: REQ-06
  `V_COVER(C_START_WRITE, h_we && h_addr == 12'h020 && h_wdata[0]) // req: REQ-09
  `V_COVER(C_STATUS_READ, h_re && h_addr == 12'h028) // req: REQ-12
endmodule
