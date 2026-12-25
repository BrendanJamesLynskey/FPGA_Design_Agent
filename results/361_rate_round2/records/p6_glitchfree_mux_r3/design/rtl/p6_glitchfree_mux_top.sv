// Board top: power-on reset, JTAG register bus, GT reference clock buffer and the register core.
module p6_glitchfree_mux_top (
    input  logic       clk_c3,
    input  logic       gt_refclk_p,
    input  logic       gt_refclk_n,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic        rst, clk_b, refclk_o_unused, refclk_odiv2;
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    por_reset u_por (.clk(clk_c3), .rst(rst));

    // GT reference clock buffer only (no transceiver channel). The O output reaches only the GT
    // quad, not the fabric; ODIV2 (REFCLK_HROW_CK_SEL 2'b00 = same rate as O) goes through a
    // BUFG_GT (DIV = 1) onto the global clock network as clock B.
    IBUFDS_GTE4 #(.REFCLK_HROW_CK_SEL(2'b00)) u_refbuf (
        .I(gt_refclk_p), .IB(gt_refclk_n), .CEB(1'b0), .O(refclk_o_unused), .ODIV2(refclk_odiv2));

    BUFG_GT u_refbufg (.I(refclk_odiv2), .CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0),
                       .DIV(3'b000), .O(clk_b));

    jtag_bus u_bus (.clk(clk_c3), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                    .h_wdata(h_wdata), .h_rdata(h_rdata));

    p6_glitchfree_mux_core u_core (.clk(clk_c3), .rst(rst), .clk_b(clk_b), .h_we(h_we), .h_re(h_re),
                                   .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
                                   .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
