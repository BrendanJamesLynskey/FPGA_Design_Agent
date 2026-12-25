// Simulation models of the Xilinx primitives and XPM macros used by the design. Synthesis uses the real ones.
`ifndef SYNTHESIS
module PULLUP (
    inout wire O
);
    pullup (O);
endmodule

module xpm_cdc_single #(
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 1
) (
    output logic dest_out,
    input  logic dest_clk,
    input  logic src_clk,
    input  logic src_in
);
    logic [DEST_SYNC_FF-1:0] ff = '1;
    always_ff @(posedge dest_clk) ff <= {ff[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = ff[DEST_SYNC_FF-1];
    logic unused_ok;
    assign unused_ok = src_clk;
endmodule

module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF    = 4,
    parameter int INIT_SYNC_FF    = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    output logic dest_arst,
    input  logic dest_clk,
    input  logic src_arst
);
    localparam logic ASSERT_LVL = (RST_ACTIVE_HIGH != 0);
    logic a;
    logic [DEST_SYNC_FF-1:0] ff = {DEST_SYNC_FF{ASSERT_LVL}};
    assign a = (src_arst == ASSERT_LVL);
    always_ff @(posedge dest_clk or posedge a) begin
        if (a) ff <= {DEST_SYNC_FF{ASSERT_LVL}};
        else   ff <= {ff[DEST_SYNC_FF-2:0], ~ASSERT_LVL};
    end
    assign dest_arst = ff[DEST_SYNC_FF-1];
endmodule
`endif
