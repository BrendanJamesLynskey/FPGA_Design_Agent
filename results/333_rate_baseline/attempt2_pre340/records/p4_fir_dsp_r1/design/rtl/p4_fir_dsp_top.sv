// p4_fir_dsp_top: board top of the 32-tap symmetric FIR on the KR260.
// Power-on reset counter (clk), MMCM 25 MHz -> 250 MHz (clk_dp), jtag_bus (BSCANE2 USER4) and the register core.
module p4_fir_dsp_top #(
    parameter integer DESIGN_ID = 546570241,
    parameter integer FIFO_DEPTH = 1024,
    parameter integer SHIFT = 15,
    parameter integer ROUND_CONST = 16384,
    parameter integer MMCM_MULT = 40,
    parameter integer MMCM_DIV = 4,
    parameter integer RESET_HOLD_CYCLES = 16
) (
    input  logic       clk,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    // ---------------- clock: MMCM VCO 1000 MHz, /4 = 250 MHz ----------------
    logic clk_fb;
    logic clk_dp_raw;
    logic clk_dp;
    logic mmcm_locked;
    logic locked_clk;

    MMCME4_BASE #(
        .BANDWIDTH("OPTIMIZED"),
        .CLKFBOUT_MULT_F(real'(MMCM_MULT)),
        .CLKIN1_PERIOD(40.0),
        .CLKOUT0_DIVIDE_F(real'(MMCM_DIV)),
        .DIVCLK_DIVIDE(1)
    ) u_mmcm (
        .CLKIN1(clk), .CLKFBIN(clk_fb), .PWRDWN(1'b0), .RST(1'b0),
        .CLKFBOUT(clk_fb), .CLKOUT0(clk_dp_raw), .LOCKED(mmcm_locked));

    BUFG u_bufg_dp (.I(clk_dp_raw), .O(clk_dp));

    xpm_cdc_single #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_locked_sync (
        .src_clk(clk), .src_in(mmcm_locked), .dest_clk(clk), .dest_out(locked_clk));

    // ---------------- power-on reset, active high, held RESET_HOLD_CYCLES clocks ----------------
    logic [4:0] por_cnt = 5'd0;
    logic       rst = 1'b1;
    always_ff @(posedge clk) begin
        if (por_cnt != 5'(RESET_HOLD_CYCLES)) por_cnt <= por_cnt + 5'd1;
        rst <= (por_cnt != 5'(RESET_HOLD_CYCLES)) || !locked_clk;
    end

    // ---------------- host register bus and core ----------------
    logic        h_we;
    logic        h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata;
    logic [31:0] h_rdata;

    jtag_bus u_jtag (
        .clk(clk), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata),
        .h_rdata(h_rdata));

    p4_fir_dsp_core #(
        .DESIGN_ID(DESIGN_ID), .FIFO_DEPTH(FIFO_DEPTH), .SHIFT(SHIFT), .ROUND_CONST(ROUND_CONST)
    ) u_core (
        .clk(clk), .clk_dp(clk_dp), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
        .h_wdata(h_wdata), .h_rdata(h_rdata), .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
