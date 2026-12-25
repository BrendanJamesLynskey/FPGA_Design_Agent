// p5_async_fifo_soak: board top. Only wires the JTAG register bus (jtag_bus, used unchanged from data/) to the
// register core. rst is tied low: no power-on reset or reset source is added (the core keeps its rst port).
module p5_async_fifo_soak #(
    parameter logic [31:0] DESIGN_ID               = 32'h20950001,
    parameter int unsigned FIFO_DEPTH_WORDS        = 512,
    parameter int unsigned DATA_WIDTH              = 32,
    parameter logic [31:0] PRBS_SEED               = 32'h7FFFFFFF,
    parameter int unsigned SLOW_READ_PERIOD_CYCLES = 8
) (
    input  logic       clk_25,
    input  logic       gt_refclk_p,
    input  logic       gt_refclk_n,
    output logic       sfp_tx_disable,
    output logic [1:0] led
);
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_bus (
        .clk(clk_25), .rst(1'b0),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata)
    );

    soak_core #(
        .DESIGN_ID(DESIGN_ID), .FIFO_DEPTH_WORDS(FIFO_DEPTH_WORDS), .DATA_WIDTH(DATA_WIDTH),
        .PRBS_SEED(PRBS_SEED), .SLOW_READ_PERIOD_CYCLES(SLOW_READ_PERIOD_CYCLES)
    ) u_core (
        .clk_25(clk_25), .gt_refclk_p(gt_refclk_p), .gt_refclk_n(gt_refclk_n), .rst(1'b0),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable)
    );
endmodule
