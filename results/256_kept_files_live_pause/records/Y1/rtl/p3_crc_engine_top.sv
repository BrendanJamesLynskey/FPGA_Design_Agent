// Board top: MMCM (25 -> 156.25 MHz), reset generator, USR_ACCESSE2, jtag_bus and the core.
module p3_crc_engine_top (
    input  logic       clk25,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic clk_fb, clk_mmcm, clk, locked;
    MMCME4_BASE #(
        .CLKFBOUT_MULT_F(50.0), .CLKIN1_PERIOD(40.0), .CLKOUT0_DIVIDE_F(8.0), .DIVCLK_DIVIDE(1)
    ) u_mmcm (
        .CLKIN1(clk25), .CLKFBIN(clk_fb), .RST(1'b0), .PWRDWN(1'b0),
        .CLKOUT0(clk_mmcm), .CLKFBOUT(clk_fb), .LOCKED(locked)
    );
    BUFG u_bufg (.O(clk), .I(clk_mmcm));

    // Reset: asynchronous assert while the MMCM is unlocked, synchronous release, then held 16 more clocks.
    logic lock_sync_n, rst;
    logic [3:0] rst_cnt;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst_sync (
        .dest_clk(clk), .src_arst(locked), .dest_arst(lock_sync_n));
    always_ff @(posedge clk) begin
        if (!lock_sync_n) begin rst <= 1'b1; rst_cnt <= 4'd0; end
        else if (rst_cnt != 4'd15) rst_cnt <= rst_cnt + 4'd1;
        else rst <= 1'b0;
    end

    logic [31:0] build_raw, build_id;
    /* verilator lint_off UNUSEDSIGNAL */
    logic usr_valid, usr_cfgclk;
    /* verilator lint_on UNUSEDSIGNAL */
    USR_ACCESSE2 u_usr (.DATA(build_raw), .DATAVALID(usr_valid), .CFGCLK(usr_cfgclk));

    // USR_ACCESS is a static configuration word: bring it into clk through a synchroniser
    // so no path starts at the CFGCLK-timed primitive and ends in the read mux.
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0),
                           .SRC_INPUT_REG(0), .WIDTH(32)) u_build_sync (
        .src_clk(1'b0), .src_in(build_raw), .dest_clk(clk), .dest_out(build_id));

    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;
    jtag_bus u_jtag (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                     .h_wdata(h_wdata), .h_rdata(h_rdata));

    p3_crc_engine_core u_core (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                               .h_wdata(h_wdata), .h_rdata(h_rdata), .build_id(build_id), .led(led));

    assign sfp_tx_disable = 1'b1;
endmodule
