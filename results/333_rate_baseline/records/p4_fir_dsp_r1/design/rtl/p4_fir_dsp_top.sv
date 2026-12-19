// p4_fir_dsp_top: board top. MMCM (25 MHz -> 250 MHz), power-up reset generator, jtag_bus, register core.
module p4_fir_dsp_top #(
    parameter int RST_HOLD_CYCLES = 8
) (
    input  logic       clk_25mhz,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    // ---- clk_dsp: MMCM VCO 25 MHz x 40 = 1000 MHz, CLKOUT0 / 4 = 250 MHz ----
    logic clk_fb, clk_dsp_raw, clk_dsp, locked, locked_s;

    MMCME4_BASE #(
        .CLKFBOUT_MULT_F(40.0),
        .DIVCLK_DIVIDE(1),
        .CLKIN1_PERIOD(40.0),
        .CLKOUT0_DIVIDE_F(4.0)
    ) u_mmcm (
        .CLKIN1(clk_25mhz),
        .CLKFBIN(clk_fb),
        .CLKFBOUT(clk_fb),
        .CLKOUT0(clk_dsp_raw),
        .LOCKED(locked),
        .PWRDWN(1'b0),
        .RST(1'b0)
    );

    BUFG u_bufg_dsp (.I(clk_dsp_raw), .O(clk_dsp));

    // LOCKED is asynchronous to clk
    xpm_cdc_single #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_locked (
        .src_clk(1'b0), .src_in(locked), .dest_clk(clk_25mhz), .dest_out(locked_s)
    );

    // ---- power-up reset: active high, held RST_HOLD_CYCLES clk after the MMCM is locked ----
    logic       rst = 1'b1;
    logic [3:0] hold = 4'd0;
    always_ff @(posedge clk_25mhz) begin
        if (!locked_s) begin
            hold <= 4'd0;
            rst  <= 1'b1;
        end else if (hold != 4'(RST_HOLD_CYCLES)) begin
            hold <= hold + 4'd1;
            rst  <= 1'b1;
        end else begin
            rst  <= 1'b0;
        end
    end

    // ---- host register bus over JTAG ----
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_bus (
        .clk(clk_25mhz), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata)
    );

    p4_fir_dsp_core u_core (
        .clk(clk_25mhz), .clk_dsp(clk_dsp), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable)
    );
endmodule
