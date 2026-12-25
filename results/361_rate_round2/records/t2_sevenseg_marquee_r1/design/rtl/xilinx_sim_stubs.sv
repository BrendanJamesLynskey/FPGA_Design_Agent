// Simulation model of xpm_cdc_async_rst (real primitive is used in synthesis).
// Like the primitive, dest_arst has the same polarity as src_arst (RST_ACTIVE_HIGH).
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
    localparam logic ACT = (RST_ACTIVE_HIGH != 0) ? 1'b1 : 1'b0;
    logic [DEST_SYNC_FF-1:0] q;
    wire asserted = (src_arst == ACT);

    always_ff @(posedge dest_clk or posedge asserted) begin
        if (asserted) q <= {DEST_SYNC_FF{ACT}};
        else          q <= {q[DEST_SYNC_FF-2:0], ~ACT};
    end
    assign dest_arst = q[DEST_SYNC_FF-1];
endmodule
`endif
