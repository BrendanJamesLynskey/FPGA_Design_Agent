// p5_async_fifo_top: board top. Only the jtag_bus, the power-up reset generator, the GT reference clock
// buffer and the core. The reader clock is the SFP+ MGTREFCLK0 reference clock (IBUFDS_GTE4 ODIV2 ->
// BUFG_GT); no GT transceiver channel is used.
module p5_async_fifo_top (
    input  logic       clk_25,
    input  logic       gt_refclk_p,
    input  logic       gt_refclk_n,
    output logic       sfp_tx_disable,
    output logic [1:0] led
);
    // ---- power-up reset: 8 clocks after configuration, then async assert / sync release ----
    logic [3:0] por_cnt = 4'd0;
    logic       por_rst = 1'b1;
    always_ff @(posedge clk_25) begin
        if (!por_cnt[3]) por_cnt <= por_cnt + 4'd1;
        por_rst <= !por_cnt[3];
    end

    logic rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_clk (
        .src_arst(por_rst), .dest_clk(clk_25), .dest_arst(rst));

    // ---- GT reference clock buffer only ----
    logic gt_odiv2;
    logic gt_clk;
    logic unused_gt_o;
    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00)) u_gt_ibuf (
        .I(gt_refclk_p), .IB(gt_refclk_n), .CEB(1'b0), .O(unused_gt_o), .ODIV2(gt_odiv2));
    BUFG_GT u_gt_bufg (
        .CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0), .DIV(3'b000), .I(gt_odiv2), .O(gt_clk));

    // ---- register bus ----
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_jtag (
        .clk(clk_25), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata));

    p5_async_fifo_core u_core (
        .clk(clk_25), .rst(rst), .gt_refclk(gt_clk),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .sfp_tx_disable(sfp_tx_disable), .led(led));
endmodule
