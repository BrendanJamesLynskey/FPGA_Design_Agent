// Thin top: MMCM (25 -> 156.25 MHz), reset generator, jtag_bus and the register core.
module p3_crc_engine_top (
    input  logic       clk_25mhz,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic clk_mmcm, clk_fb, locked, clk;
    logic rst_n, rst;

    // VCO = 25 MHz x 37.5 = 937.5 MHz; CLKOUT0 = VCO / 6 = 156.25 MHz
    MMCME4_BASE #(
        .CLKFBOUT_MULT_F (37.5),
        .CLKIN1_PERIOD   (40.0),
        .CLKOUT0_DIVIDE_F(6.0),
        .DIVCLK_DIVIDE   (1)
    ) u_mmcm (
        .CLKIN1  (clk_25mhz),
        .CLKFBIN (clk_fb),
        .RST     (1'b0),
        .PWRDWN  (1'b0),
        .CLKOUT0 (clk_mmcm),
        .CLKFBOUT(clk_fb),
        .LOCKED  (locked)
    );
    BUFG u_bufg (.I(clk_mmcm), .O(clk));

    // Asynchronous assert (lock lost), synchronous release after 4 clk cycles. Inverted once to active-high rst.
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst (
        .dest_clk (clk),
        .src_arst (locked),
        .dest_arst(rst_n)
    );
    assign rst = ~rst_n;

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
