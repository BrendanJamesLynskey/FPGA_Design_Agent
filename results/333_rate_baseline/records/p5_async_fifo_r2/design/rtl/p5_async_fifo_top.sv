// Board top: JTAG register bus, reset generator, GT reference clock buffer and the register core.
module p5_async_fifo_top #(
    parameter int DESIGN_ID               = 546635777,
    parameter int FIFO_DEPTH              = 512,
    parameter int DATA_WIDTH              = 32,
    parameter int PRBS_SEED               = 2147483647,
    parameter int SLOW_READ_PERIOD_CLOCKS = 8
) (
    input  logic       clk_25,
    input  logic       gt_refclk_p,
    input  logic       gt_refclk_n,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic        gt_odiv2;
    logic        gt_clk;
    logic        rst_jt;
    logic        h_we;
    logic        h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata;
    logic [31:0] h_rdata;

    // GT reference clock: IBUFDS_GTE4 (ODIV2 equals the input clock) to a BUFG_GT; no transceiver channel
    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00)) u_gt_buf (
        .I(gt_refclk_p), .IB(gt_refclk_n), .CEB(1'b0), .ODIV2(gt_odiv2));
    BUFG_GT u_bufg_gt (.I(gt_odiv2), .CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0), .DIV(3'b000), .O(gt_clk));

    // reset generator for the JTAG bus: asserted at start-up, released synchronously (no power-up counter)
    xpm_cdc_async_rst #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_jt (
        .dest_clk(clk_25), .src_arst(1'b0), .dest_arst(rst_jt));

    jtag_bus u_jtag (
        .clk(clk_25), .rst(rst_jt), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata));

    // the core makes its own per-domain reset (asynchronous assert, synchronous release); no board reset pin
    p5_async_fifo_core #(
        .DESIGN_ID(DESIGN_ID), .FIFO_DEPTH(FIFO_DEPTH), .DATA_WIDTH(DATA_WIDTH), .PRBS_SEED(PRBS_SEED),
        .SLOW_READ_PERIOD_CLOCKS(SLOW_READ_PERIOD_CLOCKS)) u_core (
        .clk(clk_25), .rst(1'b0), .gt_refclk(gt_clk),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
