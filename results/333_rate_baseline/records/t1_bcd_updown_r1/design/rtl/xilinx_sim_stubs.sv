// Simulation models of the XPM macros used by the top (synthesis uses the real macros).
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
    logic [DEST_SYNC_FF-1:0] pipe;
    wire  asserted = (RST_ACTIVE_HIGH != 0) ? src_arst : ~src_arst;
    wire  [DEST_SYNC_FF-1:0] aval = (RST_ACTIVE_HIGH != 0) ? '1 : '0;
    always_ff @(posedge dest_clk or posedge asserted) begin
        if (asserted) pipe <= aval;
        else          pipe <= {pipe[DEST_SYNC_FF-2:0], (RST_ACTIVE_HIGH != 0) ? 1'b0 : 1'b1};
    end
    assign dest_arst = pipe[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 1,
    parameter int WIDTH          = 2
) (
    output logic [WIDTH-1:0] dest_out,
    input  logic             dest_clk,
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in
);
    logic [WIDTH-1:0] pipe [DEST_SYNC_FF];
    always_ff @(posedge dest_clk) begin
        pipe[0] <= src_in;
        for (int i = 1; i < DEST_SYNC_FF; i++) pipe[i] <= pipe[i-1];
    end
    assign dest_out = pipe[DEST_SYNC_FF-1];
    wire unused_clk = src_clk;
endmodule
`endif
