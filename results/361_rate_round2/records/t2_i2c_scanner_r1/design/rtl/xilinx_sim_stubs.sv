// Simulation models of the XPM macros used by the design. Synthesis uses the real XPM.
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
    logic [DEST_SYNC_FF-1:0] sr;
    initial sr = '1;
    always_ff @(posedge dest_clk) sr <= {sr[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = sr[DEST_SYNC_FF-1];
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
    localparam logic ACT = (RST_ACTIVE_HIGH != 0);
    initial sr = {DEST_SYNC_FF{ACT}};
    always_ff @(posedge dest_clk or posedge src_arst or negedge src_arst) begin
        if (src_arst == ACT) sr <= {DEST_SYNC_FF{ACT}};
        else                 sr <= {sr[DEST_SYNC_FF-2:0], ~ACT};
    end
    assign dest_arst = sr[DEST_SYNC_FF-1];
endmodule
`endif
