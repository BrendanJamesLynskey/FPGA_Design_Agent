// Binds the port-only checker into the register core.
bind p5_async_fifo_core p5_async_fifo_checker u_p5_async_fifo_checker (
  .clk(clk),
  .rst(rst),
  .h_we(h_we),
  .h_re(h_re),
  .h_addr(h_addr),
  .h_wdata(h_wdata),
  .h_rdata(h_rdata)
);
