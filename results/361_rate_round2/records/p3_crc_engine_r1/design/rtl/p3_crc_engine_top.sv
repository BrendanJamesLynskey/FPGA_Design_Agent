// Thin top: MMCM (25 MHz -> 156.25 MHz), reset generator, jtag_bus and the register core.
module p3_crc_engine_top (
    input  logic       clk_25,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic clk_fb, clk_mmcm, locked, clk, rst;

    // VCO = 25 MHz * 37.5 = 937.5 MHz (valid 800-1600 MHz for speed grade -2; 781.25 MHz was not).
    // CLKOUT0 = 937.5 / 6 = 156.25 MHz, same design clock.
    MMCME4_ADV #(
        .CLKIN1_PERIOD    (40.0),
        .CLKFBOUT_MULT_F  (37.5),
        .CLKOUT0_DIVIDE_F (6.0),
        .DIVCLK_DIVIDE    (1)
    ) u_mmcm (
        .CLKIN1   (clk_25),
        .CLKFBIN  (clk_fb),
        .RST      (1'b0),
        .PWRDWN   (1'b0),
        .CLKFBOUT (clk_fb),
        .CLKOUT0  (clk_mmcm),
        .LOCKED   (locked)
    );

    BUFG u_bufg (.I(clk_mmcm), .O(clk));

    // rst is held while the MMCM is unlocked, released synchronously after 4 clk cycles.
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst (
        .src_arst (~locked),
        .dest_clk (clk),
        .dest_arst(rst)
    );

    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_jtag_bus (
        .clk(clk), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata)
    );

    p3_crc_engine_core u_core (
        .clk(clk), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable)
    );
endmodule
