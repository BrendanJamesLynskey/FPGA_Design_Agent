// fir32_top: board top. Only the JTAG register bus, the reset generator, the MMCM and the core.
module fir32_top (
    input  logic       clk_25,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    // ---- MMCM: 25 MHz x 40 = 1000 MHz VCO, / 4 = 250 MHz clk_dp ----
    logic clk_fb, clk_dp_raw, clk_dp, locked;
    MMCME4_BASE #(
        .BANDWIDTH("OPTIMIZED"), .CLKFBOUT_MULT_F(40.0), .CLKFBOUT_PHASE(0.0), .CLKIN1_PERIOD(40.0),
        .CLKOUT0_DIVIDE_F(4.0), .DIVCLK_DIVIDE(1), .STARTUP_WAIT("FALSE")
    ) u_mmcm (
        .CLKIN1(clk_25), .CLKFBIN(clk_fb), .PWRDWN(1'b0), .RST(1'b0),
        .CLKFBOUT(clk_fb), .CLKOUT0(clk_dp_raw), .LOCKED(locked));
    BUFG u_bufg_dp (.I(clk_dp_raw), .O(clk_dp));

    // ---- reset: held for 16 clk_25 cycles after power-on and while the MMCM is not locked ----
    // locked is asynchronous to clk_25: taken by xpm_cdc_async_rst (low = reset), then a power-on counter.
    logic locked_s;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_lock_rst (
        .dest_clk(clk_25), .src_arst(locked), .dest_arst(locked_s));
    logic [4:0] por_cnt = 5'd0;
    logic       rst = 1'b1;
    always_ff @(posedge clk_25) begin
        if (!locked_s) begin
            por_cnt <= 5'd0;
            rst     <= 1'b1;
        end else if (por_cnt != 5'd16) begin
            por_cnt <= por_cnt + 5'd1;
            rst     <= 1'b1;
        end else begin
            rst     <= 1'b0;
        end
    end

    // ---- JTAG register bus (supplied, unchanged) ----
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;
    jtag_bus u_bus (.clk(clk_25), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                    .h_wdata(h_wdata), .h_rdata(h_rdata));

    fir32_core u_core (
        .clk(clk_25), .clk_dp(clk_dp), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
