// Thin top: MMCM (25 -> 156.25 MHz), reset generator, jtag_bus, core, USR_ACCESSE2.
module p3_crc_engine_top (
    input  logic       clk_25mhz,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic clk_fb, clk_mmcm, clk, locked, rst;
    MMCME4_BASE #(.CLKFBOUT_MULT_F(50.0), .DIVCLK_DIVIDE(1), .CLKIN1_PERIOD(40.0), .CLKOUT0_DIVIDE_F(8.0)) u_mmcm (
        .CLKIN1(clk_25mhz), .CLKFBIN(clk_fb), .PWRDWN(1'b0), .RST(1'b0),
        .CLKOUT0(clk_mmcm), .CLKFBOUT(clk_fb), .LOCKED(locked));
    BUFG u_bufg (.I(clk_mmcm), .O(clk));

    // Reset: asserted asynchronously while the MMCM is unlocked, released synchronously in clk.
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst (
        .dest_clk(clk), .src_arst(~locked), .dest_arst(rst));

    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata, build_word;
    logic        cfgclk, datavalid;
    USR_ACCESSE2 u_usr (.DATA(build_word), .CFGCLK(cfgclk), .DATAVALID(datavalid));

    jtag_bus u_bus (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                    .h_wdata(h_wdata), .h_rdata(h_rdata));

    logic [1:0] core_led;
    p3_crc_engine_core u_core (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                               .h_wdata(h_wdata), .h_rdata(h_rdata), .build_word(build_word), .led(core_led));

    /* verilator lint_off UNUSEDSIGNAL */
    logic unused;
    assign unused = cfgclk ^ datavalid ^ core_led[0];
    /* verilator lint_on UNUSEDSIGNAL */

    assign led = {core_led[1], locked};   // led[0] = MMCM lock, led[1] toggles on push
    assign sfp_tx_disable = 1'b1;
endmodule
