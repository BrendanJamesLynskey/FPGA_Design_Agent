// p3_crc_engine_top: thin top. MMCM (25 MHz -> 156.25 MHz), reset generator, jtag_bus, core.
module p3_crc_engine_top (
    input  logic       clk_25,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    // ---- clock: MMCM, VCO = 25 MHz x 50 = 1250 MHz, /8 = 156.25 MHz ----
    logic clk_fb, clk_mmcm, clk, locked;
    MMCME4_BASE #(
        .CLKFBOUT_MULT_F  (50.0),
        .CLKIN1_PERIOD    (40.0),
        .CLKOUT0_DIVIDE_F (8.0),
        .DIVCLK_DIVIDE    (1)
    ) u_mmcm (
        .CLKIN1   (clk_25),
        .CLKFBIN  (clk_fb),
        .PWRDWN   (1'b0),
        .RST      (1'b0),
        .CLKFBOUT (clk_fb),
        .CLKOUT0  (clk_mmcm),
        .LOCKED   (locked)
    );
    BUFG u_bufg (.I(clk_mmcm), .O(clk));

    // ---- reset: high while the MMCM is unlocked and for 8 clk cycles after lock ----
    logic locked_s;
    xpm_cdc_single #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_lock_sync (
        .src_clk(clk_25), .src_in(locked), .dest_clk(clk), .dest_out(locked_s));

    logic       rst = 1'b1;     // reprogram model: starts asserted from the configuration
    logic [3:0] hold = 4'd0;
    always_ff @(posedge clk) begin
        if (!locked_s) begin
            hold <= 4'd0;
            rst  <= 1'b1;
        end else if (hold != 4'd8) begin
            hold <= hold + 4'd1;
        end else begin
            rst <= 1'b0;
        end
    end

    // ---- register bus and core ----
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_jtag_bus (
        .clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re),
        .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata));

    p3_crc_engine_core u_core (
        .clk(clk), .rst(rst), .locked(locked_s),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
