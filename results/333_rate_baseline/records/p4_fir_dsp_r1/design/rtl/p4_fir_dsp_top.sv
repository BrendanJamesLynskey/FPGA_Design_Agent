// p4_fir_dsp_top: board top. clk_25 -> BUFG (register bus clock) and MMCM (dp_clk = 25 MHz * DP_CLK_MULT / DP_CLK_DIV),
// internal reset (8 clk after the MMCM locks), jtag_bus (register bus) and p4_fir_dsp_core.
module p4_fir_dsp_top #(
    parameter int          DP_CLK_MULT = 10,
    parameter int          DP_CLK_DIV  = 1,
    parameter logic [31:0] DESIGN_ID   = 32'd546570241
) (
    input  logic       clk_25,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic clk, dp_clk_raw, dp_clk, clkfb_raw, clkfb, locked, locked_s;

    BUFG u_bufg_clk (.I(clk_25), .O(clk));

    // VCO = 25 MHz * 40 = 1000 MHz; dp_clk = VCO / (40 * DP_CLK_DIV / DP_CLK_MULT) = 250 MHz for 10 / 1.
    MMCME4_ADV #(
        .BANDWIDTH("OPTIMIZED"), .CLKFBOUT_MULT_F(40.0), .CLKIN1_PERIOD(40.0),
        .CLKOUT0_DIVIDE_F(40.0 * real'(DP_CLK_DIV) / real'(DP_CLK_MULT)), .DIVCLK_DIVIDE(1)
    ) u_mmcm (
        .CLKIN1(clk_25), .CLKFBIN(clkfb), .RST(1'b0), .PWRDWN(1'b0),
        .CLKFBOUT(clkfb_raw), .CLKOUT0(dp_clk_raw), .LOCKED(locked));
    BUFG u_bufg_fb (.I(clkfb_raw), .O(clkfb));
    BUFG u_bufg_dp (.I(dp_clk_raw), .O(dp_clk));

    xpm_cdc_single #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_locked (
        .src_clk(clk), .src_in(locked), .dest_clk(clk), .dest_out(locked_s));

    // rst: high from power-up, held until the MMCM has been locked for 8 clk.
    logic       rst = 1'b1;
    logic [3:0] rst_cnt = 4'd0;
    always_ff @(posedge clk) begin
        if (!locked_s) begin
            rst     <= 1'b1;
            rst_cnt <= 4'd0;
        end else if (rst_cnt != 4'd8) begin
            rst     <= 1'b1;
            rst_cnt <= rst_cnt + 4'd1;
        end else begin
            rst <= 1'b0;
        end
    end

    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_jtag (
        .clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata));

    p4_fir_dsp_core #(.FIFO_DEPTH(1024), .DESIGN_ID(DESIGN_ID)) u_core (
        .clk(clk), .rst(rst), .dp_clk(dp_clk),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
