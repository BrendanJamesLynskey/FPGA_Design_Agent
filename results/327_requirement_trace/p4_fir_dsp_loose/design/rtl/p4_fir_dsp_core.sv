// p4_fir_dsp_core: the simulated toplevel of the design (register port, LEDs, pin constant).
// A pass-through to fir_core, which holds the registers, the FIFO ends and the clock-domain crossings.
module p4_fir_dsp_core (
    input  logic        clk,
    input  logic        dp_clk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    fir_core u_core (
        .clk(clk), .dp_clk(dp_clk), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
