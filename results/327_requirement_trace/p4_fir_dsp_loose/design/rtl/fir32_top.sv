// fir32_top: board top. Only instantiates the MMCM, the reset generator, jtag_bus and the register core.
module fir32_top (
    input  logic       clk_25,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    // ---- MMCM: 25 MHz x 40 = 1000 MHz VCO, /4 = 250 MHz dp_clk ----
    logic mm_fb, mm_out0, dp_clk, locked;
    logic unused_fbb, unused_o0b, unused_o1, unused_o1b, unused_o2, unused_o2b, unused_o3, unused_o3b;
    logic unused_o4, unused_o5, unused_o6;

    MMCME4_BASE #(
        .BANDWIDTH       ("OPTIMIZED"),
        .CLKFBOUT_MULT_F (40.0),
        .CLKIN1_PERIOD   (40.0),
        .CLKOUT0_DIVIDE_F(4.0),
        .DIVCLK_DIVIDE   (1)
    ) u_mmcm (
        .CLKFBIN  (mm_fb),
        .CLKIN1   (clk_25),
        .PWRDWN   (1'b0),
        .RST      (1'b0),
        .CLKFBOUT (mm_fb),
        .CLKFBOUTB(unused_fbb),
        .CLKOUT0  (mm_out0),
        .CLKOUT0B (unused_o0b),
        .CLKOUT1  (unused_o1),
        .CLKOUT1B (unused_o1b),
        .CLKOUT2  (unused_o2),
        .CLKOUT2B (unused_o2b),
        .CLKOUT3  (unused_o3),
        .CLKOUT3B (unused_o3b),
        .CLKOUT4  (unused_o4),
        .CLKOUT5  (unused_o5),
        .CLKOUT6  (unused_o6),
        .LOCKED   (locked)
    );
    BUFG u_dp_bufg (.I(mm_out0), .O(dp_clk));

    // ---- reset generator: lock taken into clk, then a start-up count; rst is active high in clk ----
    logic       locked_s;      // 1 = MMCM locked, released synchronously to clk_25
    logic [4:0] up_cnt;
    logic       rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_lock (
        .dest_arst(locked_s), .dest_clk(clk_25), .src_arst(locked));

    always_ff @(posedge clk_25) begin
        if (!locked_s) begin
            up_cnt <= 5'd0;
            rst    <= 1'b1;
        end else if (up_cnt != 5'd31) begin
            up_cnt <= up_cnt + 5'd1;
        end else begin
            rst <= 1'b0;
        end
    end

    // ---- register bus and core ----
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_jtag (
        .clk(clk_25), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata));

    p4_fir_dsp_core u_core (
        .clk(clk_25), .dp_clk(dp_clk), .rst(rst),
        .h_we(h_we), .h_re(h_re), .h_addr(h_addr), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
