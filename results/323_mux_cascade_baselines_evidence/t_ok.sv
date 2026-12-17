module t_ok(input logic clk, output logic q);
  always_ff @(posedge clk) q <= ~q;
  // synthesis translate_off
  initial $display("sim only");
  // synthesis translate_on
  /* synthesis translate_off */
  initial $display("block comment form, sim only");
  /* synthesis translate_on */
endmodule
