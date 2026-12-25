bind p6_glitchfree_mux_core p6_glitchfree_mux_checker u_p6_chk (
  .clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re),
  .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata)
);
