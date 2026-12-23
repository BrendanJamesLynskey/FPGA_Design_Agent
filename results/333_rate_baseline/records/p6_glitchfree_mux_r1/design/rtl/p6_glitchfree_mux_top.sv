// Board top: JTAG register bus, power-on reset generator and the register core.
// Reset model: reprogram (no reset input); the reset only holds jtag_bus for a few clocks
// after configuration.
module p6_glitchfree_mux_top #(
    parameter int B_DIV            = 1,
    parameter int GATE_LEN_DEFAULT = 25000000,
    parameter int DESIGN_ID        = 546701313
) (
    input  logic       clk,
    input  logic       gt_refclk_p,
    input  logic       gt_refclk_n,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic [3:0] por = 4'hF;
    logic       rst;
    always_ff @(posedge clk) por <= {1'b0, por[3:1]};
    assign rst = por[0];

    logic        h_we;
    logic        h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata;
    logic [31:0] h_rdata;

    jtag_bus u_bus (
        .clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
        .h_wdata(h_wdata), .h_rdata(h_rdata)
    );

    p6_glitchfree_mux_core #(
        .B_DIV(B_DIV), .GATE_LEN_DEFAULT(GATE_LEN_DEFAULT), .DESIGN_ID(DESIGN_ID)
    ) u_core (
        .clk(clk), .gt_refclk_p(gt_refclk_p), .gt_refclk_n(gt_refclk_n),
        .led(led), .sfp_tx_disable(sfp_tx_disable),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata)
    );
endmodule
