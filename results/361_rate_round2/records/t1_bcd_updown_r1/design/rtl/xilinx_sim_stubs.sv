// Simulation models of the XPM macros used (synthesis uses the real macros).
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
    // active-low variant (RST_ACTIVE_HIGH = 0) is the one the design uses
    logic [DEST_SYNC_FF-1:0] q;
    always_ff @(posedge dest_clk or negedge src_arst) begin
        if (!src_arst) q <= '0;
        else           q <= {q[DEST_SYNC_FF-2:0], 1'b1};
    end
    assign dest_arst = q[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF   = 2,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 1,
    parameter int WIDTH          = 1
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out
);
    logic [WIDTH-1:0] q [DEST_SYNC_FF];
    always_ff @(posedge dest_clk) begin
        q[0] <= src_in;
        for (int i = 1; i < DEST_SYNC_FF; i++) q[i] <= q[i-1];
    end
    assign dest_out = q[DEST_SYNC_FF-1];
endmodule
`endif
