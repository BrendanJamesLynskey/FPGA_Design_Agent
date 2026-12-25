// Bind the port-only checker onto the top module.
bind t1_debounce_bank_top t1_debounce_bank_checker u_chk (
    .clk(CLK100MHZ),
    .rst_n(CPU_RESETN),
    .btnc(BTNC),
    .sw(SW),
    .led(LED)
);
