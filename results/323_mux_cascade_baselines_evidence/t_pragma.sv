module t_pragma(input logic clk, output logic q);
  always_ff @(posedge clk) q <= ~q;
  (* synthesis, translate_off *)
  initial $display("attr form");
endmodule
