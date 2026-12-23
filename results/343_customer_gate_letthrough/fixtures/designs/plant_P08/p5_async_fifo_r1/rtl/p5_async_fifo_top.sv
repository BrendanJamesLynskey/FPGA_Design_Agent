// Board top: JTAG register bus, power-up reset generator, reference clock buffer, register core.
module p5_async_fifo_top #(
    parameter int FIFO_DEPTH            = 512,
    parameter int PRBS_SEED             = 2147483647,
    parameter int SLOW_READ_DIV         = 8,
    parameter int DESIGN_ID             = 546635777,
    parameter int LED_TOGGLE_WORDS_LOG2 = 20,
    parameter int INJECT_BIT            = 0
) (
    input  logic       clk_25,
    input  logic       gt_refclk_p,
    input  logic       gt_refclk_n,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    // Power-up reset: held for 16 clk_25 clocks after configuration, then taken by xpm_cdc_async_rst.
    logic [3:0] por_cnt = 4'd0;
    logic       por_q   = 1'b1;
    always_ff @(posedge clk_25) begin
        if (por_cnt != 4'hF) por_cnt <= por_cnt + 4'd1;
        else                 por_q   <= 1'b0;
    end

    logic rst_25;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_25 (
        .dest_arst(rst_25), .dest_clk(clk_25), .src_arst(por_q));

    // Reader reference clock: only the buffer, no GT channel.
    logic gt_o_unused, gt_odiv2, gt_clk;
    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00)) u_ibufds_gt (
        .I(gt_refclk_p), .IB(gt_refclk_n), .CEB(1'b0), .O(gt_o_unused), .ODIV2(gt_odiv2));
    BUFG_GT u_bufg_gt (.CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0), .DIV(3'b000), .I(gt_odiv2), .O(gt_clk));

    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_bus (
        .clk(clk_25), .rst(rst_25), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata));

    p5_async_fifo_core #(
        .FIFO_DEPTH(FIFO_DEPTH), .PRBS_SEED(PRBS_SEED), .SLOW_READ_DIV(SLOW_READ_DIV), .DESIGN_ID(DESIGN_ID),
        .LED_TOGGLE_WORDS_LOG2(LED_TOGGLE_WORDS_LOG2), .INJECT_BIT(INJECT_BIT)) u_core (
        .clk(clk_25), .rst(rst_25), .gt_refclk(gt_clk),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
