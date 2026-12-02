`ifndef SYNTHESIS
// Simulation model of xpm_cdc_single (synthesis uses the real XPM macro).
module xpm_cdc_single #(
    parameter int DEST_SYNC_FF = 2,
    parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG = 1
) (
    input  logic src_clk,
    input  logic src_in,
    input  logic dest_clk,
    output logic dest_out
);
  logic [DEST_SYNC_FF-1:0] sr = '0;
  always_ff @(posedge dest_clk) sr <= {sr[DEST_SYNC_FF-2:0], src_in};
  assign dest_out = sr[DEST_SYNC_FF-1];
  /* verilator lint_off UNUSEDSIGNAL */
  logic unused_ok;
  assign unused_ok = src_clk;
  /* verilator lint_on UNUSEDSIGNAL */
endmodule
`endif
