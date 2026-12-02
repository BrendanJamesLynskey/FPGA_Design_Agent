// Simulation stub of xpm_cdc_single; synthesis uses the real XPM macro.
`ifndef SYNTHESIS
module xpm_cdc_single #(
  parameter int DEST_SYNC_FF   = 4,
  parameter int INIT_SYNC_FF   = 0,
  parameter int SIM_ASSERT_CHK = 0,
  parameter int SRC_INPUT_REG  = 1
) (
  input  logic src_clk,
  input  logic src_in,
  input  logic dest_clk,
  output logic dest_out
);
  /* verilator lint_off UNUSEDSIGNAL */
  logic unused_src_clk;
  /* verilator lint_on UNUSEDSIGNAL */
  assign unused_src_clk = src_clk;
  logic [DEST_SYNC_FF-1:0] sync_r;
  initial sync_r = (INIT_SYNC_FF != 0) ? '1 : '0;
  always_ff @(posedge dest_clk) begin
    sync_r <= {sync_r[DEST_SYNC_FF-2:0], src_in};
  end
  assign dest_out = sync_r[DEST_SYNC_FF-1];
endmodule
`endif
