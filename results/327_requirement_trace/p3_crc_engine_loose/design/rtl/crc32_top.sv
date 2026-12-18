// Thin top: MMCM 25 -> 100 MHz, reset synchroniser, jtag_bus (supplied, unchanged) and crc32_core.
module crc32_top (
    input  logic       clk25,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic clk25_b, clk_fb, clk_mmcm, clk, locked, rst;
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    BUFG u_bufg_in (.I(clk25), .O(clk25_b));

    MMCME4_BASE #(.CLKIN1_PERIOD(40.0), .CLKFBOUT_MULT_F(40.0), .DIVCLK_DIVIDE(1), .CLKOUT0_DIVIDE_F(10.0)) u_mmcm (
        .CLKIN1(clk25_b), .CLKFBIN(clk_fb), .RST(1'b0), .PWRDWN(1'b0),
        .CLKOUT0(clk_mmcm), .CLKFBOUT(clk_fb), .LOCKED(locked));

    BUFG u_bufg_clk (.I(clk_mmcm), .O(clk));

    // Not-locked taken asynchronously, released synchronously to clk; active high inside.
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst (
        .dest_clk(clk), .src_arst(~locked), .dest_arst(rst));

    jtag_bus u_jtag_bus (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                         .h_wdata(h_wdata), .h_rdata(h_rdata));

    crc32_core u_core (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                       .h_wdata(h_wdata), .h_rdata(h_rdata), .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
