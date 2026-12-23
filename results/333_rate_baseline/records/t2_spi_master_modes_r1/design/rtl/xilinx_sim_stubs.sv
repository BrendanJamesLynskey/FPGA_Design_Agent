// Simulation models of the XPM macros used (synthesis uses the real ones).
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
    logic [DEST_SYNC_FF-1:0] q;
    logic                    arst_act;
    assign arst_act = (RST_ACTIVE_HIGH != 0) ? src_arst : ~src_arst;
    always_ff @(posedge dest_clk or posedge arst_act) begin
        if (arst_act) q <= '1;
        else          q <= {q[DEST_SYNC_FF-2:0], 1'b0};
    end
    assign dest_arst = (RST_ACTIVE_HIGH != 0) ? q[DEST_SYNC_FF-1] : ~q[DEST_SYNC_FF-1];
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
    logic [DEST_SYNC_FF-1:0] q;
    always_ff @(posedge dest_clk) q <= {q[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = q[DEST_SYNC_FF-1];
    logic unused_ok;
    assign unused_ok = &{1'b0, src_clk};
endmodule
`endif
