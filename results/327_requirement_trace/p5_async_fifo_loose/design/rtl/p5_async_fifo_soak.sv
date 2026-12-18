// Board top: reference clock input, power-on reset, JTAG register bus and the register core.
module p5_async_fifo_soak #(
    parameter int DEPTH                = 512,
    parameter int DATA_WIDTH           = 32,
    parameter int PRBS_SEED            = 2147483647,
    parameter int DESIGN_ID            = 546635777,
    parameter int SLOW_READ_DIV_CYCLES = 8,
    parameter int RST_CYCLES           = 8,
    parameter int COUNTER_WIDTH        = 32
) (
    input  logic       clk25,
    input  logic       gt_refclk_p,
    input  logic       gt_refclk_n,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic        rst25, refclk_odiv2, gt_refclk;
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    // SFP+ MGTREFCLK0 as a fabric clock (no GT channel); ODIV2 runs at the reference rate.
    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00)) u_gt_ibuf (
        .I(gt_refclk_p), .IB(gt_refclk_n), .CEB(1'b0), .ODIV2(refclk_odiv2));
    BUFG_GT u_gt_bufg (
        .I(refclk_odiv2), .CE(1'b1), .DIV(3'b000), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0), .O(gt_refclk));

    rst_gen #(.RST_CYCLES(RST_CYCLES)) u_rst (.clk25(clk25), .rst25(rst25));

    jtag_bus u_jtag (
        .clk(clk25), .rst(rst25), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata));

    p5_async_fifo_core #(
        .DEPTH(DEPTH), .DATA_WIDTH(DATA_WIDTH), .PRBS_SEED(PRBS_SEED), .DESIGN_ID(DESIGN_ID),
        .SLOW_READ_DIV_CYCLES(SLOW_READ_DIV_CYCLES), .COUNTER_WIDTH(COUNTER_WIDTH)) u_core (
        .clk25(clk25), .gt_refclk(gt_refclk), .rst(rst25),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
