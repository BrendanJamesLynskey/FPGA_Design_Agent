bind t1_gray_stepper_top gray_checker u_gray_checker (
  .clk (CLK100MHZ),
  .rst (~CPU_RESETN),
  .led (LED),
  .btn (BTNU)
);
