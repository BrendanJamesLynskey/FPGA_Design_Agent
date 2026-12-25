// i2c_io: the bus-side pads of TMP_SCL / TMP_SDA: the board's pull-ups (PULLUP primitive) and the input
// synchronisers. The open-drain drivers sit in the top.
module i2c_io (
    input  logic clk,
    inout  wire  scl_pad,   // pad level (asynchronous), read only here
    inout  wire  sda_pad,
    output logic scl_in,    // synchronised bus level
    output logic sda_in
);
    PULLUP u_pu_scl (.O(scl_pad));
    PULLUP u_pu_sda (.O(sda_pad));

    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_sync_scl (
        .dest_out(scl_in), .dest_clk(clk), .src_clk(1'b0), .src_in(scl_pad));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_sync_sda (
        .dest_out(sda_in), .dest_clk(clk), .src_clk(1'b0), .src_in(sda_pad));
endmodule
