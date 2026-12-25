// p3_crc_engine_top: board top. MMCM (25 MHz -> 156.25 MHz), reset generator, jtag_bus and the register core.
module p3_crc_engine_top (
    input  logic       clk_25,
    output logic [1:0] led
);
    logic clk_fb, clk_mmcm, clk, locked;

    // VCO 25 MHz x 50 = 1250 MHz; /8 -> 156.25 MHz
    MMCME2_BASE #(
        .CLKIN1_PERIOD(40.0),
        .CLKFBOUT_MULT_F(50.0),
        .CLKOUT0_DIVIDE_F(8.0),
        .DIVCLK_DIVIDE(1)
    ) u_mmcm (
        .CLKIN1(clk_25), .CLKFBIN(clk_fb), .RST(1'b0), .PWRDWN(1'b0),
        .CLKOUT0(clk_mmcm), .CLKFBOUT(clk_fb), .LOCKED(locked)
    );
    BUFG u_bufg (.I(clk_mmcm), .O(clk));

    // rst (active high) held while the MMCM is unlocked, released synchronously to clk
    logic rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst (
        .dest_clk(clk), .src_arst(~locked), .dest_arst(rst)
    );

    // locked level into clk for the LED
    logic locked_s;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_lock (
        .src_clk(clk_25), .src_in(locked), .dest_clk(clk), .dest_out(locked_s)
    );

    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;
    logic [1:0]  core_led;

    jtag_bus u_jtag (
        .clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata)
    );

    p3_crc_engine_core u_core (
        .clk(clk), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata),
        .h_rdata(h_rdata), .led(core_led)
    );

    // led[0] shows MMCM locked (core led[0] is a constant 0, ORed in so it is used);
    // led[1] comes from the core (0)
    assign led = {core_led[1], locked_s | core_led[0]};
endmodule
