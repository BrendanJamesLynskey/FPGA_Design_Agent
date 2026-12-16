// Brief 319: the smallest design with a two-input clock mux on two unrelated clocks, a register on each source clock exchanging data with the mux fanout
// (UG949 Fig. 101 paths A and C), and an MMCM output on its own clock domain. Synthesis only, xc7a35t.
module p319_mux (input wire clk0_p, input wire clk1_p, input wire sel_in, input wire d,
                 output reg q0, output reg q1, output reg qm, output reg qx);
  wire clkm, mm_o, mm_fb, mm_b;
  reg sel_r = 1'b0;
  always @(posedge clk0_p) sel_r <= sel_in;
  BUFGMUX_CTRL u_mux (.I0(clk0_p), .I1(clk1_p), .S(sel_r), .O(clkm));
  reg [15:0] r0 = 16'h1, r1 = 16'h1, rm = 16'h1, back = 16'h0;
  always @(posedge clk0_p) r0 <= {r0[14:0], r0[15] ^ r0[13]};
  always @(posedge clk1_p) r1 <= {r1[14:0], r1[15] ^ r1[13]};
  always @(posedge clkm) rm <= r0 ^ r1 ^ {rm[14:0], rm[15]};          // paths A and B into the mux fanout
  always @(posedge clk0_p) back <= rm;                                // path C out of it
  always @(posedge clk0_p) q0 <= ^back;
  always @(posedge clk1_p) q1 <= ^r1;
  always @(posedge clkm) qm <= ^rm;
  MMCME2_BASE #(.CLKIN1_PERIOD(10.0), .CLKFBOUT_MULT_F(9.0), .CLKOUT0_DIVIDE_F(9.0))
    u_mmcm (.CLKIN1(clk0_p), .CLKFBIN(mm_fb), .CLKFBOUT(mm_fb), .CLKOUT0(mm_o), .RST(1'b0), .PWRDWN(1'b0), .LOCKED(), .CLKFBOUTB(), .CLKOUT0B(), .CLKOUT1(), .CLKOUT1B(),
            .CLKOUT2(), .CLKOUT2B(), .CLKOUT3(), .CLKOUT3B(), .CLKOUT4(), .CLKOUT5(), .CLKOUT6());
  wire mm_g;
  BUFG u_mmbuf (.I(mm_o), .O(mm_g));
  reg dd = 1'b0, d1 = 1'b0;
  always @(posedge clk1_p) dd <= d;
  always @(posedge mm_g) begin d1 <= dd; qx <= d1; end
endmodule
