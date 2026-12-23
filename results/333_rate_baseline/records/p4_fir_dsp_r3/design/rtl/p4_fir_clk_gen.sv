// 250 MHz from the 25 MHz board clock: one MMCM (VCO 1000 MHz = 25 x 40, CLKOUT0 divide 4).
// The BUFG that makes clk_dp from clk_mmcm sits in the top.
module p4_fir_clk_gen (
    input  logic clk_in,
    output logic clk_mmcm
);
    logic clkfb;
    MMCME4_BASE #(
        .BANDWIDTH       ("OPTIMIZED"),
        .CLKFBOUT_MULT_F (40.0),
        .CLKIN1_PERIOD   (40.0),
        .CLKOUT0_DIVIDE_F(4.0),
        .DIVCLK_DIVIDE   (1)
    ) u_mmcm (
        .CLKIN1  (clk_in),
        .CLKFBIN (clkfb),
        .CLKFBOUT(clkfb),
        .CLKOUT0 (clk_mmcm)
    );
endmodule
