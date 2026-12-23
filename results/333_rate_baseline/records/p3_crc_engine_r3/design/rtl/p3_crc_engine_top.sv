// Thin top: MMCM 25 -> 156.25 MHz, reset generator, jtag_bus, core.
module p3_crc_engine_top (
    input  logic       clk25,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic clk25_b, clk_fb, clk_mmcm, clk, locked;
    BUFG u_bufg_in (.I(clk25), .O(clk25_b));
    MMCME4_BASE #(
        .BANDWIDTH("OPTIMIZED"), .CLKIN1_PERIOD(40.0), .DIVCLK_DIVIDE(1),
        .CLKFBOUT_MULT_F(37.5), .CLKOUT0_DIVIDE_F(6.0)
    ) u_mmcm (
        .CLKIN1(clk25_b), .CLKFBIN(clk_fb), .CLKFBOUT(clk_fb), .CLKOUT0(clk_mmcm),
        .LOCKED(locked), .RST(1'b0), .PWRDWN(1'b0)
    );
    BUFG u_bufg_clk (.I(clk_mmcm), .O(clk));

    // locked into clk, then rst held 8 clk cycles after lock (reset model: reprogram)
    logic locked_s;
    xpm_cdc_single #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_lock_sync (
        .src_clk(clk25_b), .src_in(locked), .dest_clk(clk), .dest_out(locked_s));

    logic       rst = 1'b1;
    logic [3:0] hold = '0;
    always_ff @(posedge clk) begin
        if (!locked_s) begin
            hold <= '0;
            rst  <= 1'b1;
        end else if (hold == 4'd8) begin
            rst  <= 1'b0;
        end else begin
            hold <= hold + 4'd1;
        end
    end

    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;
    logic [1:0]  core_led;
    jtag_bus u_jtag (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                     .h_wdata(h_wdata), .h_rdata(h_rdata));
    p3_crc_engine_core u_core (.clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                               .h_wdata(h_wdata), .h_rdata(h_rdata), .led(core_led));
    assign led = {core_led[1], locked_s & core_led[0]};  // led[0] MMCM locked, led[1] push toggle
    assign sfp_tx_disable = 1'b1;                        // laser off, no GT used
endmodule
