// Port-only checker for the register port of p5_async_fifo_core (covers only).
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
  always @(posedge clk) begin
    past_ok <= 1'b1;
    if (rst) seen_rst <= 1'b1;
  end

  `V_COVER(C_reg_read,      h_re) // req: REQ-30
  `V_COVER(C_scratch_write, h_we && h_addr == 12'h008) // req: REQ-34
  `V_COVER(C_ctrl_run,      h_we && h_addr == 12'h010 && h_wdata[0]) // req: REQ-13
  `V_COVER(C_ctrl_slow,     h_we && h_addr == 12'h010 && h_wdata[1]) // req: REQ-08
  `V_COVER(C_ctrl_clear,    h_we && h_addr == 12'h010 && h_wdata[2]) // req: REQ-14
  `V_COVER(C_ctrl_inject,   h_we && h_addr == 12'h010 && h_wdata[3]) // req: REQ-10
  `V_COVER(C_snapshot_write, h_we && h_addr == 12'h030) // req: REQ-11
  `V_COVER(C_unmapped_write, h_we && h_addr == 12'hFFC) // req: REQ-46
endmodule

bind p5_async_fifo_core p5_async_fifo_checker u_p5_chk (.*);
