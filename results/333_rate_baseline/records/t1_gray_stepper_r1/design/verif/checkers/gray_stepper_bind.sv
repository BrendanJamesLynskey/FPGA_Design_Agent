// Binds the port-only checker to the top module.
bind t1_gray_stepper_top gray_stepper_checker u_gray_stepper_checker (
    .clk (CLK100MHZ),
    .rstn(CPU_RESETN),
    .btnu(BTNU),
    .sw  (SW),
    .led (LED)
);
