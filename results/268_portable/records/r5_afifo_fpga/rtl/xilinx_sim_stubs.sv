`ifndef SYNTHESIS
// Simulation model of xpm_cdc_gray: binary in, Gray across, 2+ flop sync, binary out.
module xpm_cdc_gray #(
  parameter int DEST_SYNC_FF = 2,
  parameter int INIT_SYNC_FF = 0,
  parameter int REG_OUTPUT = 0,
  parameter int SIM_ASSERT_CHK = 0,
  parameter int SIM_LOSSLESS_GRAY_CHK = 0,
  parameter int WIDTH = 2
) (
  input  logic             src_clk,
  input  logic [WIDTH-1:0] src_in_bin,
  input  logic             dest_clk,
  output logic [WIDTH-1:0] dest_out_bin
);
  logic [WIDTH-1:0] gray_src;
  logic [WIDTH-1:0] sync [DEST_SYNC_FF];
  assign gray_src = src_in_bin ^ (src_in_bin >> 1);
  always_ff @(posedge dest_clk) begin
    sync[0] <= gray_src;
    for (int i = 1; i < DEST_SYNC_FF; i++) sync[i] <= sync[i-1];
  end
  always_comb begin
    dest_out_bin[WIDTH-1] = sync[DEST_SYNC_FF-1][WIDTH-1];
    for (int j = WIDTH-2; j >= 0; j--)
      dest_out_bin[j] = dest_out_bin[j+1] ^ sync[DEST_SYNC_FF-1][j];
  end
  /* verilator lint_off UNUSEDSIGNAL */
  logic unused_ok;
  assign unused_ok = src_clk;
  /* verilator lint_on UNUSEDSIGNAL */
endmodule
`endif
