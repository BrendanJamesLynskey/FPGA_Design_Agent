// bind of the alarm checker onto the design top (compiled last).
bind t2_adt7420_alarm_top adt7420_checker u_adt7420_checker (
    .clk    (CLK100MHZ),
    .resetn (CPU_RESETN),
    .tmp_int(TMP_INT),
    .led    (LED)
);
