// p6_glitchfree_mux_top: board top. Only the JTAG register bus and the core. No reset input
// (reset model "reprogram"): jtag_bus gets a constant-low reset, registers start from initial values.
module p6_glitchfree_mux_top #(
    parameter int B_DIV = 1,
    parameter int GATE_LEN_DEFAULT = 25000000,
    parameter int GATE_LEN_MIN = 1000,
    parameter int DESIGN_ID = 546701313
) (
    input  logic       clk_c3,
    input  logic       mgtrefclk0_p,
    input  logic       mgtrefclk0_n,
    output logic       sfp_tx_disable,
    output logic [1:0] led
);
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_bus (
        .clk(clk_c3), .rst(1'b0),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata));

    p6_glitchfree_mux_core #(
        .B_DIV(B_DIV), .GATE_LEN_DEFAULT(GATE_LEN_DEFAULT), .GATE_LEN_MIN(GATE_LEN_MIN), .DESIGN_ID(DESIGN_ID)
    ) u_core (
        .clk(clk_c3), .mgtrefclk0_p(mgtrefclk0_p), .mgtrefclk0_n(mgtrefclk0_n),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .sfp_tx_disable(sfp_tx_disable), .led(led));
endmodule
