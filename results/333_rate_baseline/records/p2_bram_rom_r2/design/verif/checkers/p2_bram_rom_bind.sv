bind p2_bram_rom_core p2_bram_rom_checker u_p2_checker (
    .clk(clk),
    .rst(rst),
    .h_we(h_we),
    .h_re(h_re),
    .h_rdata(h_rdata),
    .led(led)
);
