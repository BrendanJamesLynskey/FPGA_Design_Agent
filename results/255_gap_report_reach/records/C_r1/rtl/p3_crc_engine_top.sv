module p3_crc_engine_top (
    input  logic       clk_25,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic clk_fb, clk_mmcm, clk, locked;
    MMCME4_ADV #(
        .CLKFBOUT_MULT_F(37.5), .CLKIN1_PERIOD(40.0), .DIVCLK_DIVIDE(1), .CLKOUT0_DIVIDE_F(6.0)
    ) u_mmcm (
        .CLKIN1(clk_25), .CLKFBIN(clk_fb), .RST(1'b0), .PWRDWN(1'b0),
        .CLKOUT0(clk_mmcm), .CLKFBOUT(clk_fb), .LOCKED(locked));
    BUFG u_bufg (.I(clk_mmcm), .O(clk));

    logic [31:0] build_raw, build_id;
    logic        usr_valid, usr_cfgclk;
    USR_ACCESSE2 u_usr (.DATA(build_raw), .DATAVALID(usr_valid), .CFGCLK(usr_cfgclk));
    /* verilator lint_off UNUSEDSIGNAL */
    wire unused_usr = usr_valid ^ usr_cfgclk;
    /* verilator lint_on UNUSEDSIGNAL */

    // USR_ACCESS word is static after configuration; cross it from CCLK to clk through a synchroniser.
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0), .WIDTH(32)) u_build_cdc (
        .src_clk(1'b0), .src_in(build_raw), .dest_clk(clk), .dest_out(build_id));

    logic rst;
    p3_reset_gen #(.RESET_HOLD_CYCLES(8)) u_rst (.clk(clk), .locked(locked), .rst(rst));

    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;
    jtag_bus u_bus (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                    .h_wdata(h_wdata), .h_rdata(h_rdata));

    p3_crc_engine_core u_core (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                               .h_wdata(h_wdata), .h_rdata(h_rdata), .build_id(build_id),
                               .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
