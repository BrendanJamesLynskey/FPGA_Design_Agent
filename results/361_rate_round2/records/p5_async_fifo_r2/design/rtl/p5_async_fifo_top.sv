// Board top: reference clock buffer, power-on reset, jtag_bus and the register core.
// DATA_WIDTH (32) and COUNTER_WIDTH (32) of the request are fixed in the RTL and are not parameters here.
module p5_async_fifo_top #(
    parameter logic [31:0] DESIGN_ID            = 32'h20950001,
    parameter int          FIFO_DEPTH           = 512,
    parameter logic [31:0] PRBS_SEED            = 32'h7FFFFFFF,
    parameter int          SLOW_READ_DIV_CYCLES = 8,
    parameter int          RESET_HOLD_CYCLES    = 16
) (
    input  logic       clk_c3,
    input  logic       gt_refclk_p,
    input  logic       gt_refclk_n,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    // ---- power-on reset: high for RESET_HOLD_CYCLES clk_c3 clocks after configuration
    localparam int PW = $clog2(RESET_HOLD_CYCLES + 1);

    logic [PW-1:0] por_cnt = '0;
    logic          rst_por = 1'b1;

    always_ff @(posedge clk_c3) begin
        if (por_cnt != PW'(RESET_HOLD_CYCLES)) por_cnt <= por_cnt + 1'b1;
        rst_por <= (por_cnt < PW'(RESET_HOLD_CYCLES - 1));
    end

    // ---- reference clock: IBUFDS_GTE4 (no transceiver), ODIV2 (= O) through BUFG_GT
    logic refclk_odiv2, clk_gt;

    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00)) u_refbuf (
        .CEB(1'b0), .I(gt_refclk_p), .IB(gt_refclk_n), .ODIV2(refclk_odiv2));

    BUFG_GT u_bufg_gt (
        .CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0), .DIV(3'b000), .I(refclk_odiv2), .O(clk_gt));

    // ---- register bus and core
    logic        rst_bus, h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_jtag (
        .clk(clk_c3), .rst(rst_bus), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
        .h_wdata(h_wdata), .h_rdata(h_rdata));

    p5_async_fifo_core #(
        .DESIGN_ID(DESIGN_ID), .FIFO_DEPTH(FIFO_DEPTH), .PRBS_SEED(PRBS_SEED),
        .SLOW_READ_DIV_CYCLES(SLOW_READ_DIV_CYCLES)
    ) u_core (
        .clk(clk_c3), .clk_gt(clk_gt), .rst(rst_por),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable), .rst_bus(rst_bus));
endmodule
