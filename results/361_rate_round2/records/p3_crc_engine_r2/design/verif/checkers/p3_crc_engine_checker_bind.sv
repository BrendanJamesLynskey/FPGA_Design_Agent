bind p3_crc_engine_core p3_crc_engine_checker u_crc_chk (
    .clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re),
    .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata)
);
