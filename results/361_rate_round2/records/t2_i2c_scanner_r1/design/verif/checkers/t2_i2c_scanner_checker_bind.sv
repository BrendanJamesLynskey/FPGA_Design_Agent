// Binds the port-only checker to the top module.
bind t2_i2c_scanner_top t2_i2c_scanner_checker u_t2_i2c_scanner_checker (
    .clk(CLK100MHZ),
    .rst(~CPU_RESETN),
    .led(LED),
    .scl(TMP_SCL),
    .sda(TMP_SDA)
);
