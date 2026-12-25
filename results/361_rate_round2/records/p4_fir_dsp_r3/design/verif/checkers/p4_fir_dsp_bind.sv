// Binds the port-only checker to the core.
bind p4_fir_dsp_core p4_fir_dsp_checker u_fir_chk (
    .clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re),
    .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata)
);
