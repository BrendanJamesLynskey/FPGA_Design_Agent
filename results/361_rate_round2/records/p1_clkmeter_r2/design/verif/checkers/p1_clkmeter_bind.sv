// Bind of the port-only checker onto the register core.
bind p1_clkmeter_core p1_clkmeter_checker u_chk (
  .clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
  .h_wdata(h_wdata), .h_rdata(h_rdata), .led(led), .sfp_tx_disable(sfp_tx_disable)
);
