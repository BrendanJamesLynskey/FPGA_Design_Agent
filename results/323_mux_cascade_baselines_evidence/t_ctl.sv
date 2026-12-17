module t_ctl(input logic clk, output logic q);
  always_ff @(posedge clk) q <= ~q;
  NOT_A_KEYWORD_CTL bad_ctl ;;; (
endmodule
