// Board top: clock buffers, power-up reset, JTAG register bus and the register core.
module p6_glitchfree_mux_top (
    input  logic       clk_c3,
    input  logic       gt_refclk_p,
    input  logic       gt_refclk_n,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic        clk;
    logic        refclk_odiv2;
    logic        gt_refclk_g;
    logic        rst, rst_arst;
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    BUFG u_bufg_c3 (.I(clk_c3), .O(clk));

    // clock B: MGTREFCLK0 through IBUFDS_GTE4 (ODIV2 = O undivided with REFCLK_HROW_CK_SEL 00), then BUFG_GT
    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00)) u_ibufds_gt (
        .I(gt_refclk_p), .IB(gt_refclk_n), .CEB(1'b0), .ODIV2(refclk_odiv2));

    BUFG_GT u_bufg_gt (.I(refclk_odiv2), .CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0), .DIV(3'b000), .O(gt_refclk_g));

    p6_rst_gen #(.HOLD(8)) u_rst_gen (.clk(clk), .rst(rst), .rst_arst(rst_arst));

    jtag_bus u_jtag (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata));

    p6_glitchfree_mux_core u_core (
        .clk_c3(clk), .rst(rst_arst), .gt_refclk(gt_refclk_g),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
