// pulse_xing: one xpm_cdc_pulse crossing, the subject of brief 252's pulse-spacing bench. src_clk and dst_clk are unrelated clocks.
module pulse_xing #(parameter integer DEST_SYNC_FF = 2) (
    input  wire src_clk,
    input  wire dst_clk,
    input  wire src_pulse,
    output wire dest_pulse
);
    xpm_cdc_pulse #(.DEST_SYNC_FF(DEST_SYNC_FF), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .RST_USED(0), .SIM_ASSERT_CHK(1)) u (
        .src_clk(src_clk), .src_pulse(src_pulse), .src_rst(1'b0), .dest_clk(dst_clk), .dest_pulse(dest_pulse), .dest_rst(1'b0));
endmodule
