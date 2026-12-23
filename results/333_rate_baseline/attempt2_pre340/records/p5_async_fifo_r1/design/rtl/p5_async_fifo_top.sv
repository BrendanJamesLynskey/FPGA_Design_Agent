// Board top: power-on reset, JTAG register bus, GT reference clock buffer, register core.
module p5_async_fifo_top #(
    parameter int FIFO_DEPTH = 512,
    parameter int PRBS_SEED = 2147483647,
    parameter int SLOW_READ_DIV_CYCLES = 8,
    parameter int DESIGN_ID = 546635777,
    parameter int COUNTER_WIDTH = 32,
    parameter int SYNC_STAGES = 2
) (
    input  logic       clk_wr,
    input  logic       gt_refclk_p,
    input  logic       gt_refclk_n,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    // power-on reset: about 16 clk_wr cycles, active high.
    // rst_por feeds the core's asynchronous-reset synchronisers; rst_bus is its own register for the bus's
    // synchronous reset (one net is never used both ways).
    logic [4:0] por_cnt = 5'd0;
    logic       rst_por = 1'b1;
    logic       rst_bus = 1'b1;
    always_ff @(posedge clk_wr) begin
        if (!por_cnt[4]) por_cnt <= por_cnt + 1'b1;
        rst_por <= !por_cnt[4];
        rst_bus <= !por_cnt[4];
    end

    // reader clock: MGTREFCLK0 through IBUFDS_GTE4 (ODIV2 = O, undivided) and BUFG_GT
    logic refclk;
    logic refclk_odiv2;
    logic clk_rd;
    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00)) u_gt_ibuf (
        .I(gt_refclk_p), .IB(gt_refclk_n), .CEB(1'b0), .O(refclk), .ODIV2(refclk_odiv2));
    // CE is constant 1 (the O output has no other use)
    BUFG_GT u_gt_bufg (.CE(1'b1 | refclk), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0), .DIV(3'b000),
                       .I(refclk_odiv2), .O(clk_rd));

    // register bus
    logic        h_we;
    logic        h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata;
    logic [31:0] h_rdata;

    jtag_bus u_bus (.clk(clk_wr), .rst(rst_bus), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                    .h_wdata(h_wdata), .h_rdata(h_rdata));

    soak_core #(.COUNTER_WIDTH(COUNTER_WIDTH), .FIFO_DEPTH(FIFO_DEPTH), .PRBS_SEED(PRBS_SEED),
                .SLOW_READ_DIV_CYCLES(SLOW_READ_DIV_CYCLES), .DESIGN_ID(DESIGN_ID),
                .SYNC_STAGES(SYNC_STAGES)) u_core (
        .clk(clk_wr), .clk_rd(clk_rd), .rst(rst_por), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
        .h_wdata(h_wdata), .h_rdata(h_rdata), .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
