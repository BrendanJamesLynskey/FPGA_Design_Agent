// Simulation models of Xilinx primitives; synthesis uses the real XPM macro.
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
    logic                    src_act;
    assign src_act = (RST_ACTIVE_HIGH != 0) ? src_arst : !src_arst;

    always_ff @(posedge dest_clk or posedge src_act) begin
        if (src_act) q <= '1;
        else         q <= {q[DEST_SYNC_FF-2:0], 1'b0};
    end

    assign dest_arst = (RST_ACTIVE_HIGH != 0) ? q[DEST_SYNC_FF-1] : !q[DEST_SYNC_FF-1];
endmodule
`endif
