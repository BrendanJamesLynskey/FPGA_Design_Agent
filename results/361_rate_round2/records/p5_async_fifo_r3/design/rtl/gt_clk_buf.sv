// gt_clk_buf: GT reference clock buffer (no transceiver channel): IBUFDS_GTE4 with REFCLK_HROW_CK_SEL = 00,
// so ODIV2 runs at the reference frequency. The BUFG_GT that puts ODIV2 on the clock network is
// instantiated where the clock is used (soak_core), so every clock there comes straight from a clock primitive.
module gt_clk_buf (
    input  logic gt_refclk_p,
    input  logic gt_refclk_n,
    output logic gt_odiv2
);
    IBUFDS_GTE4 #(
        .REFCLK_EN_TX_PATH (1'b0),
        .REFCLK_HROW_CK_SEL(2'b00),
        .REFCLK_ICNTL_RX   (2'b00)
    ) u_ibufds (
        .I    (gt_refclk_p),
        .IB   (gt_refclk_n),
        .CEB  (1'b0),
        .ODIV2(gt_odiv2)
    );
endmodule
