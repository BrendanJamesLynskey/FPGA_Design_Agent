// Port-only checker for p4_fir_dsp_core (register port h_*), bound by p4_fir_dsp_bind.sv.
`include "v_macros.svh"

module p4_fir_dsp_checker (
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

  function automatic logic unm(input logic [11:0] a);
    unm = (a[1:0] == 2'b00) &&
          !(a == 12'h000 || a == 12'h004 || a == 12'h008 || a == 12'h010 || a == 12'h014 ||
            a == 12'h018 || a == 12'h01C || a == 12'h020 || a == 12'h024);
  endfunction

  // h_rdata holds until the next h_re: with no h_re in this or the previous clock it cannot move
  `V_NEXT(A_rdata_hold, !h_re && !$past(h_re), h_rdata == $past(h_rdata))  // req: REQ-45, REQ-28

  // ID read: two clocks after h_re the data is the design ID
  `V_SAME(A_id_read, $past(h_re, 2) && ($past(h_addr, 2) == 12'h000) && !$past(h_re, 1), h_rdata == 32'h20940001)  // req: REQ-31, REQ-28

  // unmapped read returns 0 two clocks after h_re
  `V_SAME(A_unmapped_read0, $past(h_re, 2) && unm($past(h_addr, 2)) && !$past(h_re, 1), h_rdata == 32'h0)  // req: REQ-29

  `V_COVER(C_read_pop, h_re && h_addr == 12'h018)  // req: REQ-19
  `V_COVER(C_write_push, h_we && h_addr == 12'h014)  // req: REQ-17
  `V_COVER(C_run_write, h_we && h_addr == 12'h010 && h_wdata[1])  // req: REQ-16
  `V_COVER(C_clear_write, h_we && h_addr == 12'h010 && h_wdata[0])  // req: REQ-14
  `V_COVER(C_unmapped_read, h_re && unm(h_addr))  // req: REQ-29
  `V_COVER(C_unmapped_write, h_we && unm(h_addr))  // req: REQ-30
  `V_COVER(C_pop_valid, h_rdata[31])  // req: REQ-19
  `V_COVER(C_id_read, h_re && h_addr == 12'h000)  // req: REQ-31
endmodule
