bind t2_qspi_sfdp_top t2_qspi_sfdp_checker u_t2_qspi_sfdp_checker (
    .clk(CLK100MHZ),
    .csn(QSPI_CSN),
    .dq0(QSPI_DQ0),
    .dq2(QSPI_DQ2),
    .dq3(QSPI_DQ3),
    .uart_tx(UART_RXD_OUT)
);
