// Simulation models of the two XPM macros the top uses. Synthesis uses the real macros.
`ifndef SYNTHESIS
module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF    = 2,
    parameter int INIT_SYNC_FF    = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    input  logic dest_clk,
    input  logic src_arst,
    output logic dest_arst
);
    logic [DEST_SYNC_FF-1:0] q;
    wire  asserted = (RST_ACTIVE_HIGH != 0) ? src_arst : ~src_arst;
    wire  [DEST_SYNC_FF-1:0] ones = '1;
    wire  [DEST_SYNC_FF-1:0] zeros = '0;
    wire  [DEST_SYNC_FF-1:0] rst_v = (RST_ACTIVE_HIGH != 0) ? ones : zeros;
    wire  [DEST_SYNC_FF-1:0] rel_v = (RST_ACTIVE_HIGH != 0) ? zeros : ones;

    always_ff @(posedge dest_clk or posedge asserted) begin
        if (asserted) q <= rst_v;
        else          q <= {q[DEST_SYNC_FF-2:0], rel_v[0]};
    end
    assign dest_arst = q[DEST_SYNC_FF-1];
endmodule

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
    logic [DEST_SYNC_FF-1:0] q = '0;
    logic src_r = 1'b0;
    always_ff @(posedge src_clk) src_r <= src_in;
    wire  d_in = (SRC_INPUT_REG != 0) ? src_r : src_in;
    always_ff @(posedge dest_clk) q <= {q[DEST_SYNC_FF-2:0], d_in};
    assign dest_out = q[DEST_SYNC_FF-1];
endmodule
`endif
