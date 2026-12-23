bind t2_i2c_cmd_master_top i2c_checker u_i2c_checker (
    .clk(CLK100MHZ),
    .rst(~CPU_RESETN),
    .uart_rx_in(UART_TXD_IN),
    .uart_tx_out(UART_RXD_OUT)
);
