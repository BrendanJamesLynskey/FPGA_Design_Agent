// Port-only checker for p1_clkmeter_core (bound in p1_clkmeter_bind.sv).
`include "v_macros.svh"

module p1_clkmeter_checker (
  input logic        clk,
  input logic        rst,
  input logic        h_we,
  input logic        h_re,
  input logic [11:0] h_addr,
  input logic [31:0] h_wdata,
  input logic [31:0] h_rdata,
  input logic [1:0]  led,
  input logic        sfp_tx_disable
);
  logic seen_rst = 1'b0;
  logic past_ok  = 1'b0;
  logic re_d1 = 1'b0, re_d2 = 1'b0, re_d3 = 1'b0;
  logic [31:0] rdata_d = 32'd0;
  logic led_en_sh = 1'b0;
  logic [4:0] off_cnt = 5'd0;

  wire ctrl_wr = h_we && (h_addr[11:2] == 10'd5);
  wire led_en_next = ctrl_wr ? h_wdata[1] : led_en_sh;

  always @(posedge clk) begin
    past_ok <= 1'b1;
    if (rst) seen_rst <= 1'b1;
    re_d1 <= h_re;
    re_d2 <= re_d1;
    re_d3 <= re_d2;
    rdata_d <= h_rdata;
    if (rst) begin
      led_en_sh <= 1'b0;
      off_cnt   <= 5'd0;
    end else begin
      led_en_sh <= led_en_next;
      if (led_en_next) off_cnt <= 5'd0;
      else if (off_cnt != 5'd31) off_cnt <= off_cnt + 5'd1;
    end
  end

  `V_SAME(A_sfp_const, 1'b1, sfp_tx_disable)  // req: REQ-29
  `V_SAME(A_led_off, off_cnt >= 5'd30, led == 2'b00)  // req: REQ-16
  `V_RST(A_led1_rst, led[1] == 1'b0)  // req: REQ-17
  `V_SAME(A_rdata_hold, !h_re && !re_d1 && !re_d2 && !re_d3, h_rdata == rdata_d)  // req: REQ-44

  `V_COVER(C_read, h_re)  // req: REQ-23
  `V_COVER(C_write, h_we)  // req: REQ-22
  `V_COVER(C_ctrl_start, ctrl_wr && h_wdata[0])  // req: REQ-05
  `V_COVER(C_unmapped_read, h_re && (h_addr[11:2] > 10'd9))  // req: REQ-24
  `V_COVER(C_led1_hi, led[1])  // req: REQ-15
  `V_COVER(C_led0_hi, led[0])  // req: REQ-14
  `V_COVER(C_led_off_long, off_cnt >= 5'd30)  // req: REQ-16
endmodule
