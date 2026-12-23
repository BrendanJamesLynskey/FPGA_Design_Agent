// Thin top: MMCM clock generator, reset generator, jtag_bus and the register core.
module p3_crc_engine_top #(
    parameter int RST_HOLD_CYCLES = 8
) (
    input  logic       clk_25,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic        clk, locked, rst;
    logic        clkfb, clkfb_b, clk_mmcm;
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    // 25 MHz -> 156.25 MHz: VCO = 25 x 50 / 1 = 1250 MHz, CLKOUT0 = 1250 / 8 = 156.25 MHz, through a BUFG.
    MMCME4_ADV #(
        .CLKIN1_PERIOD(40.0),
        .CLKFBOUT_MULT_F(50.0),
        .DIVCLK_DIVIDE(1),
        .CLKOUT0_DIVIDE_F(8.0)
    ) u_mmcm (
        .CLKIN1(clk_25),
        .CLKFBIN(clkfb_b),
        .CLKFBOUT(clkfb),
        .CLKOUT0(clk_mmcm),
        .LOCKED(locked),
        .RST(1'b0),
        .PWRDWN(1'b0)
    );
    BUFG u_fb_bufg (.I(clkfb), .O(clkfb_b));
    BUFG u_clk_bufg (.I(clk_mmcm), .O(clk));

    rst_gen #(.HOLD_CYCLES(RST_HOLD_CYCLES)) u_rst_gen (.clk(clk), .locked(locked), .rst(rst));

    jtag_bus u_jtag_bus (
        .clk(clk), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata)
    );

    p3_crc_engine_core u_core (
        .clk(clk), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led)
    );

    // Laser off, no GT channel used.
    assign sfp_tx_disable = 1'b1;
endmodule
