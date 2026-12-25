// Binds the port-only checker into the top (read last).
bind t1_bcd_updown_top t1_bcd_updown_checker u_chk (
    .clk (CLK100MHZ),
    .rst (~CPU_RESETN),
    .LED (LED),
    .AN  (AN),
    .BTNU(BTNU),
    .BTND(BTND)
);
