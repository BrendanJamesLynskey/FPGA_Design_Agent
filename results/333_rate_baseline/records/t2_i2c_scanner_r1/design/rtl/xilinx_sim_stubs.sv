// Simulation models of the XPM CDC macros used by the top; synthesis uses the real XPM.
`ifndef SYNTHESIS
module xpm_cdc_single #(
    parameter int DEST_SYNC_FF = 2,
    parameter int INIT_SYNC_FF = 0,
    parameter int SRC_INPUT_REG = 1
) (
    input  logic src_clk,
    input  logic src_in,
    input  logic dest_clk,
    output logic dest_out
);
    logic [DEST_SYNC_FF-1:0] q = '1;
    always_ff @(posedge dest_clk) q <= {q[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = q[DEST_SYNC_FF-1];
endmodule

// active-low source reset only (RST_ACTIVE_HIGH = 0), the only use in this design
module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    input  logic src_arst,
    input  logic dest_clk,
    output logic dest_arst
);
    logic [DEST_SYNC_FF-1:0] q = '0;
    always_ff @(posedge dest_clk or negedge src_arst) begin
        if (!src_arst) q <= '0;
        else           q <= {q[DEST_SYNC_FF-2:0], 1'b1};
    end
    assign dest_arst = q[DEST_SYNC_FF-1];
endmodule
`endif
