// p3_crc_engine_top: MMCM 25 -> 156.25 MHz, reset generator, USR_ACCESSE2, jtag_bus and the core.
module p3_crc_engine_top (
    input  logic       clk_25,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic clk_fb, clk_mmcm, clk, locked, rst;

    MMCME4_BASE #(.CLKIN1_PERIOD(40.0), .CLKFBOUT_MULT_F(31.25), .DIVCLK_DIVIDE(1), .CLKOUT0_DIVIDE_F(6.0)) u_mmcm (
        .CLKIN1(clk_25), .CLKFBIN(clk_fb), .RST(1'b0), .PWRDWN(1'b0),
        .CLKOUT0(clk_mmcm), .CLKFBOUT(clk_fb), .LOCKED(locked));
    BUFG u_bufg (.I(clk_mmcm), .O(clk));

    // asynchronous assert while the MMCM is unlocked, synchronous release (4 clocks)
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst (
        .dest_clk(clk), .src_arst(~locked), .dest_arst(rst));

    logic [31:0] usr_access;
    logic        usr_cfgclk, usr_valid;
    USR_ACCESSE2 u_usr (.CFGCLK(usr_cfgclk), .DATA(usr_access), .DATAVALID(usr_valid));

    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;
    jtag_bus u_jtag (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                     .h_wdata(h_wdata), .h_rdata(h_rdata));

    logic [1:0] core_led;
    p3_crc_engine_core u_core (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                               .h_wdata(h_wdata), .h_rdata(h_rdata), .usr_access(usr_access), .led(core_led));

    assign led = {core_led[1], core_led[0] & locked};   // led[0] = MMCM locked
    assign sfp_tx_disable = 1'b1;

    /* verilator lint_off UNUSEDSIGNAL */
    logic unused_ok;
    assign unused_ok = usr_cfgclk ^ usr_valid;
    /* verilator lint_on UNUSEDSIGNAL */
endmodule
