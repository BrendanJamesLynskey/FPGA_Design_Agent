bind t1_bcd_updown_top t1_bcd_updown_checker u_t1_bcd_updown_checker (
  .clk(CLK100MHZ),
  .rst(~CPU_RESETN),
  .LED(LED),
  .AN(AN),
  .DP(DP),
  .BTNU(BTNU),
  .BTND(BTND),
  .SW(SW),
  .UART_RXD_OUT(UART_RXD_OUT)
);
