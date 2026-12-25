// p6_glitchfree_mux_top: board top. JTAG register bus, the register core and the board pins.
// Reset model reprogram: no reset input; the core's initial values start it, rst is tied low.
module p6_glitchfree_mux_top (
    input  logic       clk,
    input  logic       sfp_mgtrefclk0_p,
    input  logic       sfp_mgtrefclk0_n,
    output logic       sfp_tx_disable,
    output logic [1:0] led
);
    logic        rst;
    logic        h_we;
    logic        h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata;
    logic [31:0] h_rdata;

    assign rst = 1'b0;

    jtag_bus u_jtag_bus (
        .clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata));

    p6_glitchfree_mux_core u_core (
        .clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .sfp_mgtrefclk0_p(sfp_mgtrefclk0_p), .sfp_mgtrefclk0_n(sfp_mgtrefclk0_n),
        .sfp_tx_disable(sfp_tx_disable), .led(led));
endmodule
