// bind of the AN checker into the design top (compiled last by the flow)
bind t2_sevenseg_marquee_top marq_checker u_marq_checker (
    .clk (CLK100MHZ),
    .rst (~CPU_RESETN),
    .AN  (AN)
);
