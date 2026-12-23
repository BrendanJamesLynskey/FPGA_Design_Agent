// Binds the port-only checker into the top (read last by the flow).
bind t1_bcd_updown_top t1_bcd_updown_checker u_t1_chk (
    .clk(CLK100MHZ),
    .rstn(CPU_RESETN),
    .LED(LED),
    .AN(AN),
    .DP(DP)
);
