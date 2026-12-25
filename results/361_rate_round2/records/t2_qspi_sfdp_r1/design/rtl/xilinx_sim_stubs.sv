// Simulation models of the Xilinx primitives used; synthesis uses the real ones.
`ifndef SYNTHESIS
module STARTUPE2 #(
    parameter PROG_USR = "FALSE",
    parameter real SIM_CCLK_FREQ = 0.0
) (
    output CFGCLK,
    output CFGMCLK,
    output EOS,
    output PREQ,
    input  CLK,
    input  GSR,
    input  GTS,
    input  KEYCLEARB,
    input  PACK,
    input  USRCCLKO,
    input  USRCCLKTS,
    input  USRDONEO,
    input  USRDONETS
);
    assign CFGCLK  = 1'b0;
    assign CFGMCLK = 1'b0;
    assign EOS     = 1'b1;
    assign PREQ    = 1'b0;
endmodule

module xpm_cdc_single #(
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 1
) (
    input  src_clk,
    input  src_in,
    input  dest_clk,
    output dest_out
);
    logic [DEST_SYNC_FF-1:0] ff = '0;
    always_ff @(posedge dest_clk) ff <= {ff[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = ff[DEST_SYNC_FF-1];
endmodule
`endif
