// bind the port-only checker onto the top module
bind t1_elevator_fsm_top t1_elevator_fsm_checker u_t1_elevator_fsm_checker (
    .clk(CLK100MHZ),
    .rst(~CPU_RESETN),
    .LED(LED)
);
