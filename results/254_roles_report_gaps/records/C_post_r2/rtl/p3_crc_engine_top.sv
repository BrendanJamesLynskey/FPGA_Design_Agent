// Board top: MMCM, reset generator, USR_ACCESSE2, jtag_bus, core.
module p3_crc_engine_top (
    input  logic       clk_25mhz,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic clk_raw, clk_fb, locked, clk;
    MMCME4_ADV #(.CLKIN1_PERIOD(40.0), .CLKFBOUT_MULT_F(37.5), .DIVCLK_DIVIDE(1),
                 .CLKOUT0_DIVIDE_F(6.0)) u_mmcm (
        .CLKIN1(clk_25mhz), .CLKFBIN(clk_fb), .RST(1'b0), .PWRDWN(1'b0),
        .CLKOUT0(clk_raw), .CLKFBOUT(clk_fb), .LOCKED(locked));
    BUFG u_bufg (.I(clk_raw), .O(clk));

    // Reset: async assert on !locked, synchronous release, then 16-clock hold.
    logic unlocked, rst_a, rst;
    logic [4:0] hold = 5'd0;
    assign unlocked = ~locked;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_sync (
        .src_arst(unlocked), .dest_clk(clk), .dest_arst(rst_a));
    always_ff @(posedge clk) begin
        if (rst_a) begin hold <= 5'd0; rst <= 1'b1; end
        else begin
            if (hold != 5'd16) hold <= hold + 5'd1;
            rst <= (hold != 5'd16);
        end
    end

    logic [31:0] usr_access;
    /* verilator lint_off PINCONNECTEMPTY */
    USR_ACCESSE2 u_usr (.DATA(usr_access), .CFGCLK(), .DATAVALID());
    /* verilator lint_on PINCONNECTEMPTY */

    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;
    jtag_bus u_jtag (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                     .h_wdata(h_wdata), .h_rdata(h_rdata));

    p3_crc_engine_core u_core (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                               .h_wdata(h_wdata), .h_rdata(h_rdata), .usr_access(usr_access),
                               .led_o(led));
    assign sfp_tx_disable = 1'b1;
endmodule
