// Board top of p6_glitchfree_mux: JTAG register bus, power-on reset for the bus, the GT reference clock
// buffer (no GT channel) and the register core.
module p6_glitchfree_mux_top (
    input  logic       clk,
    input  logic       gt_refclk_p,
    input  logic       gt_refclk_n,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    // Power-on reset: 16 clk cycles after configuration (reset model: reprogram), internal only.
    logic [4:0] por_cnt = 5'd0;
    logic       rst     = 1'b1;
    always_ff @(posedge clk) begin
        if (!por_cnt[4]) por_cnt <= por_cnt + 5'd1;
        rst <= ~por_cnt[4];
    end

    // IBUFDS_GTE4 output O may only drive a GT, so it is not connected (the simulation stand-in has no
    // O pin). ODIV2 (= O, undivided, HROW_CK_SEL 00) goes to a BUFG_GT (divide 1) to reach the fabric.
    logic gt_odiv2;
    logic gt_refclk;
    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00)) u_refclk (
        .I(gt_refclk_p), .IB(gt_refclk_n), .CEB(1'b0), .ODIV2(gt_odiv2));
    BUFG_GT u_refclk_bufg (
        .CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0), .DIV(3'b000),
        .I(gt_odiv2), .O(gt_refclk));

    logic        h_we;
    logic        h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata;
    logic [31:0] h_rdata;

    jtag_bus u_bus (
        .clk(clk), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata));

    p6_glitchfree_mux_core u_core (
        .clk(clk), .rst(rst), .gt_refclk(gt_refclk),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
