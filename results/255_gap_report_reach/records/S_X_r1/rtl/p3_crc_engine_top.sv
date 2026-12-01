// Thin board top: MMCM 25 -> 156.25 MHz, reset generator, USR_ACCESSE2, jtag_bus and the register core.
module p3_crc_engine_top (
    input  logic       clk_25,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic        clkfb, clk_mmcm, clk, locked, rstn_s, rst;
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata, build_word;
    /* verilator lint_off UNUSEDSIGNAL */
    logic        cfgclk, datavalid;
    /* verilator lint_on UNUSEDSIGNAL */

    MMCME4_BASE #(.CLKIN1_PERIOD(40.0), .CLKFBOUT_MULT_F(50.0), .DIVCLK_DIVIDE(1), .CLKOUT0_DIVIDE_F(8.0)) u_mmcm (
        .CLKIN1(clk_25), .CLKFBIN(clkfb), .RST(1'b0), .PWRDWN(1'b0),
        .CLKFBOUT(clkfb), .CLKOUT0(clk_mmcm), .LOCKED(locked));
    BUFG u_bufg (.I(clk_mmcm), .O(clk));

    // lock (asynchronous) -> active-low reset, synchronous release; inverted once to the internal active-high rst
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst (
        .dest_arst(rstn_s), .dest_clk(clk), .src_arst(locked));
    assign rst = ~rstn_s;

    USR_ACCESSE2 u_usr (.CFGCLK(cfgclk), .DATA(build_word), .DATAVALID(datavalid));

    jtag_bus u_jtag (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                     .h_wdata(h_wdata), .h_rdata(h_rdata));

    p3_crc_engine_core u_core (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                               .h_wdata(h_wdata), .h_rdata(h_rdata), .usr_access(build_word),
                               .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
