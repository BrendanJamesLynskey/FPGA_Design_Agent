bind p1_clkmeter_core p1_clkmeter_checker u_p1_clkmeter_checker (
    .clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .led(led), .sfp_tx_disable(sfp_tx_disable)
);
