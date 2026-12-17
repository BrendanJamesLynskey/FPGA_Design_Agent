module t_off(input logic clk, output logic q);
  always_ff @(posedge clk) q <= ~q;
  // synthesis translate_off
  NOT_A_KEYWORD_A bad_a ;;; (
  // synthesis translate_on
  // pragma translate_off
  NOT_A_KEYWORD_B bad_b ;;; (
  // pragma translate_on
  // synopsys translate_off
  NOT_A_KEYWORD_C bad_c ;;; (
  // synopsys translate_on
endmodule
