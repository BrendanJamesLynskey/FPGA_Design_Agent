// p1_clkmeter_top: board top. GT reference clock buffer, power-on reset, jtag_bus and the register core.
module p1_clkmeter_top (
    input  logic       clk_25mhz,
    input  logic       refclk_p,
    input  logic       refclk_n,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    // GT reference clock buffer (no transceiver channel). O may only drive a GT (DRC REQP-1929),
    // so the fabric clock is ODIV2 (REFCLK_HROW_CK_SEL=2'b00: ODIV2 = O, divide by 1) through a BUFG_GT.
    logic refclk_gt_unused, refclk_odiv2, refclk;
    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00))
        u_refclk_buf (.I(refclk_p), .IB(refclk_n), .CEB(1'b0), .O(refclk_gt_unused), .ODIV2(refclk_odiv2));
    BUFG_GT u_refclk_bufg (.I(refclk_odiv2), .CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0),
                           .DIV(3'b000), .O(refclk));

    // power-on reset: active high for 16 refclk cycles after configuration (reprogram model)
    logic [4:0] por_cnt = 5'd0;
    logic       rst;
    always_ff @(posedge refclk) begin
        if (!por_cnt[4]) por_cnt <= por_cnt + 5'd1;
    end
    assign rst = ~por_cnt[4];

    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_jtag_bus (
        .clk(refclk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata));

    p1_clkmeter_core u_core (
        .clk(refclk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .clk_25mhz(clk_25mhz), .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
