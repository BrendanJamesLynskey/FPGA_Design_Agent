// Register core of the clock frequency meter (simulated toplevel): the register port h_* in the
// clock domain of clk (ref_clk), the measured c3_clk, the LEDs and sfp_tx_disable. The behaviour
// and the clock-domain crossings live in freq_core.
module p1_clkmeter_core #(
    parameter int unsigned DEFAULT_GATE_LEN        = 156250000,
    parameter int unsigned MIN_GATE_LEN            = 1000,
    parameter int unsigned DESIGN_ID               = 546373633,
    parameter int unsigned LED0_HALF_PERIOD_CYCLES = 12500000,
    parameter int unsigned LED1_HALF_PERIOD_CYCLES = 78125000,
    parameter int unsigned COUNT_WIDTH             = 32
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        c3_clk,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    freq_core #(
        .DEFAULT_GATE_LEN(DEFAULT_GATE_LEN), .MIN_GATE_LEN(MIN_GATE_LEN), .DESIGN_ID(DESIGN_ID),
        .LED0_HALF_PERIOD_CYCLES(LED0_HALF_PERIOD_CYCLES),
        .LED1_HALF_PERIOD_CYCLES(LED1_HALF_PERIOD_CYCLES), .COUNT_WIDTH(COUNT_WIDTH)
    ) u_freq (
        .clk(clk), .rst(rst), .c3_clk(c3_clk), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
        .h_wdata(h_wdata), .h_rdata(h_rdata), .led(led), .sfp_tx_disable(sfp_tx_disable)
    );
endmodule
