// Brief 322: a two-input clock mux inside a labelled generate block (the instance path Vivado uses). Synthesis only, xc7a35t.
module p322_gen (input wire clk0_p, input wire clk1_p, input wire sel_in, output reg q);
  wire clkm;
  reg sel_r = 1'b0;
  always @(posedge clk0_p) sel_r <= sel_in;
  genvar i;
  generate
    for (i = 0; i < 1; i = i + 1) begin : g_mux
      BUFGCTRL u_mux (.I0(clk0_p), .I1(clk1_p), .S0(~sel_r), .S1(sel_r), .CE0(1'b1), .CE1(1'b1), .IGNORE0(1'b0), .IGNORE1(1'b0), .O(clkm));
    end
  endgenerate
  reg [7:0] rm = 8'h1;
  always @(posedge clkm) rm <= {rm[6:0], rm[7] ^ rm[5]};
  always @(posedge clkm) q <= ^rm;
endmodule
