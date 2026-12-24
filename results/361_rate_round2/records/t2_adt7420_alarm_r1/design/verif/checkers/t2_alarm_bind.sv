// Binds the port-level checker to the design top.
bind t2_adt7420_alarm_top t2_alarm_checker u_t2_alarm_checker (
    .clk     (CLK100MHZ),
    .rstn    (CPU_RESETN),
    .tmp_int (TMP_INT),
    .led     (LED)
);
