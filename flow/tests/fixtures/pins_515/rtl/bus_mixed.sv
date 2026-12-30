// Four data bits and a strobe to a parallel part. FAULT: two of the bits leave from registers of a second clock and one straight from logic. Twin: all from one clock.
module pins_top (input logic CLK100MHZ, input logic CPU_RESETN, output logic [3:0] LED, output logic [3:0] par_d, output logic par_wr);
  logic rst, fb, raw, clk_b; logic [7:0] n; logic [3:0] v;
  reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
  MMCME2_BASE #(.CLKIN1_PERIOD(10.0), .CLKFBOUT_MULT_F(10.0), .CLKOUT0_DIVIDE_F(5.0)) u_mm (.CLKIN1(CLK100MHZ), .CLKFBIN(fb), .CLKFBOUT(fb), .CLKOUT0(raw), .PWRDWN(1'b0), .RST(1'b0));
  BUFG u_b (.I(raw), .O(clk_b));
  always_ff @(posedge CLK100MHZ)
    if (rst) begin n <= '0; v <= '0; par_wr <= 1'b0; LED <= '0; end
    else begin n <= n + 8'd1; if (&n[3:0]) v <= n[7:4] ^ {n[6:4], 1'b0}; par_wr <= n[3:0] == 4'd8; LED <= v; end
`ifdef FAULT
  logic [1:0] w;
  always_ff @(posedge clk_b) w <= v[3:2];
  assign par_d = {w, v[1] ^ v[0], v[0]};
`else
  logic [3:0] w;
  always_ff @(posedge CLK100MHZ) w <= {v[3:2], v[1] ^ v[0], v[0]};
  assign par_d = w;
`endif
endmodule
