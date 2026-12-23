// Binds the port-only checker to the design top.
bind t1_elevator_fsm_top elevator_checker u_elevator_checker (
    .clk(CLK100MHZ),
    .resetn(CPU_RESETN),
    .LED(LED)
);
