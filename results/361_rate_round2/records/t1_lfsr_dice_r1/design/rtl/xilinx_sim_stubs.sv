// Simulation models of the XPM macros used by the design; synthesis uses the real ones.
`ifndef SYNTHESIS
module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    output logic dest_arst,
    input  logic dest_clk,
    input  logic src_arst
);
    logic [DEST_SYNC_FF-1:0] ff;
    logic asserted;
    assign asserted = (RST_ACTIVE_HIGH != 0) ? src_arst : ~src_arst;
    // output level while in reset equals the active level
    always_ff @(posedge dest_clk or posedge asserted) begin
        if (asserted) ff <= (RST_ACTIVE_HIGH != 0) ? '1 : '0;
        else          ff <= {ff[DEST_SYNC_FF-2:0], (RST_ACTIVE_HIGH != 0) ? 1'b0 : 1'b1};
    end
    assign dest_arst = ff[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_single #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG = 1
) (
    output logic dest_out,
    input  logic dest_clk,
    input  logic src_clk,
    input  logic src_in
);
    logic [DEST_SYNC_FF-1:0] ff;
    always_ff @(posedge dest_clk) ff <= {ff[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = ff[DEST_SYNC_FF-1];
    logic unused_src_clk;
    assign unused_src_clk = src_clk;
endmodule
`endif
