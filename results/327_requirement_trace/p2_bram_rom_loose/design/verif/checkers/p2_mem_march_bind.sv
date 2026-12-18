bind p2_mem_march_core p2_mem_march_checker u_chk (
    .clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
    .h_wdata(h_wdata), .h_rdata(h_rdata), .led(led)
);
