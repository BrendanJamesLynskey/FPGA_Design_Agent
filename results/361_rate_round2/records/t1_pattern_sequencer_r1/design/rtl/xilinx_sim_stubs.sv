// Simulation stubs of the XPM macros used by the design; synthesis uses the real macros.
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
    logic                    act;
    localparam logic ACT_LVL = (RST_ACTIVE_HIGH != 0);
    assign act = (src_arst == ACT_LVL);
    initial sr = {DEST_SYNC_FF{ACT_LVL}};
    always_ff @(posedge dest_clk or posedge act) begin
        if (act) sr <= {DEST_SYNC_FF{ACT_LVL}};
        else     sr <= {sr[DEST_SYNC_FF-2:0], ~ACT_LVL};
    end
    assign dest_arst = sr[DEST_SYNC_FF-1];
    wire unused_ok = &{1'b0, INIT_SYNC_FF[0]};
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
    initial sr = '0;
    always_ff @(posedge dest_clk) sr <= {sr[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = sr[DEST_SYNC_FF-1];
    wire unused_ok = &{1'b0, src_clk, INIT_SYNC_FF[0], SIM_ASSERT_CHK[0], SRC_INPUT_REG[0]};
endmodule
`endif
