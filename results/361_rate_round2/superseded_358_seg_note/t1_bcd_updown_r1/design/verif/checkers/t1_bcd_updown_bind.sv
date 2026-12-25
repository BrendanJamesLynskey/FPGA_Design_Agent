// Binds the port-only checker into the design top.
bind t1_bcd_updown_top t1_bcd_updown_checker u_t1_checker (
    .clk (CLK100MHZ),
    .rst (!CPU_RESETN),
    .LED (LED),
    .AN  (AN),
    .BTNU(BTNU),
    .BTND(BTND)
);
