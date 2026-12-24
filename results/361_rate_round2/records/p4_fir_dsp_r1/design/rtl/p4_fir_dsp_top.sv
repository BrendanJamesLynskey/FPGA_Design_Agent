// p4_fir_dsp_top: board top. clk = clk_25 through a BUFG; clk_dp from an MMCME4 (250 MHz) through a BUFG,
// both clock primitives instantiated here; the startup reset, the JTAG register bus (data/jtag_bus.sv, unchanged) and the register core.
module p4_fir_dsp_top (
    input  logic       clk_25,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic        clk;
    logic        clk_dp;
    logic        clk_dp_raw;
    logic        mmcm_fb;
    logic        rst;
    logic        h_we;
    logic        h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata;
    logic [31:0] h_rdata;

    BUFG u_bufg_bus (.I(clk_25), .O(clk));

    // clk_dp = 25 MHz x 40 / 4 = 250 MHz (VCO 1000 MHz)
    MMCME4_BASE #(
        .BANDWIDTH(            "OPTIMIZED"),
        .CLKFBOUT_MULT_F(      40.0),
        .CLKFBOUT_PHASE(       0.0),
        .CLKIN1_PERIOD(        40.0),
        .CLKOUT0_DIVIDE_F(     4.0),
        .CLKOUT0_DUTY_CYCLE(   0.5),
        .CLKOUT0_PHASE(        0.0),
        .DIVCLK_DIVIDE(        1),
        .REF_JITTER1(          0.0),
        .STARTUP_WAIT(         "FALSE")
    ) u_mmcm (
        .CLKIN1  (clk_25),
        .CLKFBIN (mmcm_fb),
        .CLKFBOUT(mmcm_fb),
        .CLKOUT0 (clk_dp_raw),
        .PWRDWN  (1'b0),
        .RST     (1'b0)
    );

    BUFG u_bufg_dp (.I(clk_dp_raw), .O(clk_dp));

    startup_rst u_rst (.clk(clk), .rst(rst));

    jtag_bus u_jtag (
        .clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata));

    p4_fir_dsp_core u_core (
        .clk(clk), .clk_dp(clk_dp), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
