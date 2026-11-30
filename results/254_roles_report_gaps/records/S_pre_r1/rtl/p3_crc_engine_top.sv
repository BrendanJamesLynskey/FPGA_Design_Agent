// p3_crc_engine_top: MMCM, reset generator, jtag_bus, USR_ACCESSE2 and the core.
module p3_crc_engine_top (
    input  logic       clk_25,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic clk_fb, clk_mmcm, clk, locked, rst_n, rst;
    logic [31:0] usr_word;
    logic        usr_valid;

    // 25 MHz x 50 / 1 = 1250 MHz VCO, / 8 = 156.25 MHz
    MMCME4_ADV #(.CLKFBOUT_MULT_F(50.0), .DIVCLK_DIVIDE(1), .CLKOUT0_DIVIDE_F(8.0), .CLKIN1_PERIOD(40.0)) u_mmcm (
        .CLKIN1(clk_25), .CLKFBIN(clk_fb), .CLKFBOUT(clk_fb), .CLKOUT0(clk_mmcm), .LOCKED(locked));
    BUFG u_bufg (.I(clk_mmcm), .O(clk));

    // locked (async to clk) -> active-low reset, asserted async, released synchronously; inverted once here
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst (
        .dest_clk(clk), .src_arst(locked), .dest_arst(rst_n));
    assign rst = ~rst_n;

    USR_ACCESSE2 u_usr (.DATA(usr_word), .DATAVALID(usr_valid));

    // internal register bus (spec ports core: h_*)
    logic        h_we;
    logic        h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata;
    logic [31:0] h_rdata;

    jtag_bus u_jtag (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                     .h_wdata(h_wdata), .h_rdata(h_rdata));

    p3_crc_engine_core u_core (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                               .h_wdata(h_wdata), .h_rdata(h_rdata), .usr_access(usr_word), .led(led));

    assign sfp_tx_disable = 1'b1;

    /* verilator lint_off UNUSEDSIGNAL */
    logic unused_valid;
    assign unused_valid = usr_valid;
    /* verilator lint_on UNUSEDSIGNAL */
endmodule
