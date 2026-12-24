// Simulation models of the XPM CDC macros used here; synthesis uses the real XPM.
`ifndef SYNTHESIS
module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF    = 4,
    parameter int INIT_SYNC_FF    = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    output logic dest_arst,
    input  logic dest_clk,
    input  logic src_arst
);
    logic [DEST_SYNC_FF-1:0] sr;
    wire active = (RST_ACTIVE_HIGH != 0) ? src_arst : ~src_arst;
    wire [DEST_SYNC_FF-1:0] rstval = (RST_ACTIVE_HIGH != 0) ? '1 : '0;
    wire [DEST_SYNC_FF-1:0] relval = (RST_ACTIVE_HIGH != 0) ? '0 : '1;
    always_ff @(posedge dest_clk or posedge active) begin
        if (active) sr <= rstval;
        else        sr <= {sr[DEST_SYNC_FF-2:0], relval[0]};
    end
    assign dest_arst = sr[DEST_SYNC_FF-1];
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
    logic [DEST_SYNC_FF-1:0] sr;
    wire unused_src_clk = src_clk;
    always_ff @(posedge dest_clk) sr <= {sr[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = sr[DEST_SYNC_FF-1];
endmodule
`endif
