// Board top: MMCM 25 MHz -> 156.25 MHz, reset from lock, jtag_bus, core, USR_ACCESSE2, LEDs.
module p3_crc_engine_top (
    input  logic       clk25,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic clkfb, clkfb_b, clk_mmcm, clk, locked, rst;
    logic [31:0] build_raw, build, h_rdata, h_wdata;
    logic [11:0] h_addr;
    logic        h_we, h_re;
    logic [1:0]  core_led;

    // 25 MHz x 50 = 1250 MHz VCO, divide 8 = 156.25 MHz
    MMCME4_BASE #(.CLKIN1_PERIOD(40.0), .CLKFBOUT_MULT_F(50.0), .DIVCLK_DIVIDE(1), .CLKOUT0_DIVIDE_F(8.0)) u_mmcm (
        .CLKIN1(clk25), .CLKFBIN(clkfb_b), .PWRDWN(1'b0), .RST(1'b0),
        .CLKFBOUT(clkfb), .CLKOUT0(clk_mmcm), .LOCKED(locked));
    BUFG u_fb  (.I(clkfb), .O(clkfb_b));
    BUFG u_clk (.I(clk_mmcm), .O(clk));

    // Asynchronous assert on loss of lock, synchronous release in clk.
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst (
        .dest_clk(clk), .src_arst(~locked), .dest_arst(rst));

    /* verilator lint_off PINMISSING */
    USR_ACCESSE2 u_usr (.DATA(build_raw));
    /* verilator lint_on PINMISSING */

    // USR_ACCESS word is static after configuration (CCLK domain): take it into clk by a synchroniser.
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .SRC_INPUT_REG(0), .WIDTH(32)) u_build_sync (
        .src_clk(1'b0), .src_in(build_raw), .dest_clk(clk), .dest_out(build));

    jtag_bus u_jtag (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                     .h_wdata(h_wdata), .h_rdata(h_rdata));

    p3_crc_engine_core u_core (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                               .h_wdata(h_wdata), .h_rdata(h_rdata), .build(build), .led(core_led));

    // core_led[0] is a constant 1 in the core; led[0] shows MMCM lock instead.
    /* verilator lint_off UNUSEDSIGNAL */
    logic unused_led0;
    assign unused_led0 = core_led[0];
    /* verilator lint_on UNUSEDSIGNAL */
    assign led = {core_led[1], locked};
    assign sfp_tx_disable = 1'b1;
endmodule
