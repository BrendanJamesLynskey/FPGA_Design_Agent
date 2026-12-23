// Board top: pins, GT reference clock buffer (IBUFDS_GTE4 + BUFG_GT, no transceiver), power-on
// reset, jtag_bus and the register core.
module p5_async_fifo_top (
    input  logic       clk_25,
    input  logic       gt_refclk_p,
    input  logic       gt_refclk_n,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    // ---- power-on reset: held for about 16 clk_25 clocks, register outputs (active high) ----
    // rst_por goes to the core, which takes it through its per-domain xpm_cdc_async_rst;
    // rst_jtag is the synchronous reset of jtag_bus (its own register, one clock later).
    logic [4:0] por_cnt  = 5'd0;
    logic       por_q    = 1'b1;
    logic       rst_por  = 1'b1;
    logic       rst_jtag = 1'b1;
    always_ff @(posedge clk_25) begin
        if (!por_cnt[4]) por_cnt <= por_cnt + 5'd1;
        rst_por  <= !por_cnt[4];
        por_q    <= !por_cnt[4];
        rst_jtag <= por_q;
    end

    // ---- GT reference clock: IBUFDS_GTE4 ODIV2 -> BUFG_GT (divide 1); O is not used ----
    logic gt_odiv2, clk_rd;
    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00)) u_ibufds_gt (
        .I(gt_refclk_p), .IB(gt_refclk_n), .CEB(1'b0), .ODIV2(gt_odiv2));
    BUFG_GT u_bufg_gt (
        .I(gt_odiv2), .CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0), .DIV(3'b000), .O(clk_rd));

    // ---- register bus and core ----
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_jtag_bus (
        .clk(clk_25), .rst(rst_jtag),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata));

    p5_async_fifo_core u_core (
        .clk(clk_25), .clk_rd(clk_rd), .rst(rst_por),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led));

    assign sfp_tx_disable = 1'b1;
endmodule
