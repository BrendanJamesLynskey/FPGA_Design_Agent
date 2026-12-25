// p3_crc_engine_top: board top. Instantiates the clock-network primitives (MMCM and BUFG), the reset generator,
// jtag_bus and the core. clk25 (25 MHz) -> MMCM (VCO 1250 MHz = x50, CLKOUT0 /8) -> BUFG -> clk 156.25 MHz.
module p3_crc_engine_top #(
    parameter int RST_HOLD_CYCLES = 8
) (
    input  logic       clk25,
    output logic [1:0] led
);
    logic        clk, clk_mmcm, clk_fb, clk_fb_b, locked, rst;
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    BUFG u_bufg_fb (.I(clk_fb), .O(clk_fb_b));
    MMCME4_ADV #(
        .BANDWIDTH("OPTIMIZED"), .CLKIN1_PERIOD(40.0),
        .CLKFBOUT_MULT_F(50.0), .DIVCLK_DIVIDE(1), .CLKOUT0_DIVIDE_F(8.0)
    ) u_mmcm (
        .CLKIN1(clk25), .CLKIN2(1'b0), .CLKINSEL(1'b1),
        .CLKFBIN(clk_fb_b), .CLKFBOUT(clk_fb),
        .CLKOUT0(clk_mmcm),
        .LOCKED(locked), .PWRDWN(1'b0), .RST(1'b0)
    );
    BUFG u_bufg_clk (.I(clk_mmcm), .O(clk));

    p3_rst_gen #(.RST_HOLD_CYCLES(RST_HOLD_CYCLES)) u_rst_gen (.clk(clk), .locked(locked), .rst(rst));

    jtag_bus u_jtag (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                     .h_wdata(h_wdata), .h_rdata(h_rdata));

    p3_crc_engine_core u_core (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                               .h_wdata(h_wdata), .h_rdata(h_rdata), .led(led));
endmodule
