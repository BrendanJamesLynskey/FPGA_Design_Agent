// Board top for the KR260: MMCM (clk_dsp), reset generator, JTAG register bus and the register core.
module p4_fir_dsp_top (
    input  logic       clk_25,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic        clk;
    logic        clk_dsp_raw;
    logic        clk_dsp;
    logic        clkfb;
    logic        locked;
    logic        rst;
    logic        h_we;
    logic        h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata;
    logic [31:0] h_rdata;

    logic unused_fbb;
    logic unused_o0b;
    logic unused_o1;
    logic unused_o1b;
    logic unused_o2;
    logic unused_o2b;
    logic unused_o3;
    logic unused_o3b;
    logic unused_o4;
    logic unused_o5;
    logic unused_o6;

    assign clk = clk_25;

    // 25 MHz x 40 = 1000 MHz VCO, divided by 4: 250 MHz
    MMCME4_BASE #(
        .BANDWIDTH("OPTIMIZED"), .CLKFBOUT_MULT_F(40.0), .CLKFBOUT_PHASE(0.0), .CLKIN1_PERIOD(40.0),
        .CLKOUT0_DIVIDE_F(4.0), .CLKOUT0_DUTY_CYCLE(0.5), .CLKOUT0_PHASE(0.0), .DIVCLK_DIVIDE(1),
        .REF_JITTER1(0.0), .STARTUP_WAIT("FALSE")
    ) u_mmcm (
        .CLKIN1(clk_25), .CLKFBIN(clkfb), .PWRDWN(1'b0), .RST(1'b0),
        .CLKFBOUT(clkfb), .CLKFBOUTB(unused_fbb), .CLKOUT0(clk_dsp_raw), .CLKOUT0B(unused_o0b),
        .CLKOUT1(unused_o1), .CLKOUT1B(unused_o1b), .CLKOUT2(unused_o2), .CLKOUT2B(unused_o2b),
        .CLKOUT3(unused_o3), .CLKOUT3B(unused_o3b), .CLKOUT4(unused_o4), .CLKOUT5(unused_o5),
        .CLKOUT6(unused_o6), .LOCKED(locked));

    BUFG u_bufg_dsp (.I(clk_dsp_raw), .O(clk_dsp));

    p4_fir_dsp_rstgen u_rstgen (.clk(clk), .locked(locked), .rst(rst));

    jtag_bus u_jtag (
        .clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata));

    p4_fir_dsp_core u_core (
        .clk(clk), .clk_dsp(clk_dsp), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
        .h_wdata(h_wdata), .h_rdata(h_rdata), .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
