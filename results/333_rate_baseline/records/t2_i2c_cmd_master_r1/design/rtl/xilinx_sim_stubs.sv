// Simulation models of the two XPM macros used by the design. Synthesis uses the real macros.
`ifndef SYNTHESIS
module xpm_cdc_single #(
    parameter int DEST_SYNC_FF   = 2,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 1
) (
    input  logic src_clk,
    input  logic src_in,
    input  logic dest_clk,
    output logic dest_out
);
    logic [DEST_SYNC_FF-1:0] sr;
    always_ff @(posedge dest_clk) sr <= {sr[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = sr[DEST_SYNC_FF-1];
    /* verilator lint_off UNUSEDSIGNAL */
    logic unused_ok;
    assign unused_ok = src_clk;
    /* verilator lint_on UNUSEDSIGNAL */
endmodule

module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF    = 4,
    parameter int INIT_SYNC_FF    = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    input  logic dest_clk,
    input  logic src_arst,
    output logic dest_arst
);
    logic [DEST_SYNC_FF-1:0] sr;
    localparam logic ASSERT_V = (RST_ACTIVE_HIGH != 0);
    wire arst_now = (RST_ACTIVE_HIGH != 0) ? src_arst : ~src_arst;
    always_ff @(posedge dest_clk or posedge arst_now) begin
        if (arst_now) sr <= {DEST_SYNC_FF{ASSERT_V}};
        else          sr <= {sr[DEST_SYNC_FF-2:0], ~ASSERT_V};
    end
    assign dest_arst = sr[DEST_SYNC_FF-1];
endmodule
`endif
