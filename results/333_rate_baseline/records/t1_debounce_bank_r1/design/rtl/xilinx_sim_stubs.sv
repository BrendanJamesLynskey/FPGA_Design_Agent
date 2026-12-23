// Simulation models of the XPM macros used by the design (synthesis uses the real ones).
`ifndef SYNTHESIS
module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 1,
    parameter int VERSION        = 0,
    parameter int WIDTH          = 2
) (
    input  logic [WIDTH-1:0] src_in,
    input  logic             src_clk,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out
);
    logic [WIDTH-1:0] chain [DEST_SYNC_FF];
    always_ff @(posedge dest_clk) begin
        chain[0] <= src_in;
        for (int i = 1; i < DEST_SYNC_FF; i++) chain[i] <= chain[i-1];
    end
    assign dest_out = chain[DEST_SYNC_FF-1];
    initial for (int i = 0; i < DEST_SYNC_FF; i++) chain[i] = '0;
    logic unused_clk;
    assign unused_clk = src_clk;
endmodule

module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF    = 4,
    parameter int INIT_SYNC_FF    = 0,
    parameter int RST_ACTIVE_HIGH = 0,
    parameter int VERSION         = 0
) (
    input  logic dest_clk,
    input  logic src_arst,
    output logic dest_arst
);
    // Normalised to active-high assertion internally.
    logic arst_h;
    assign arst_h = (RST_ACTIVE_HIGH != 0) ? src_arst : ~src_arst;
    logic [DEST_SYNC_FF-1:0] chain;  // 1 = asserted
    always_ff @(posedge dest_clk or posedge arst_h) begin
        if (arst_h) chain <= '1;
        else        chain <= {chain[DEST_SYNC_FF-2:0], 1'b0};
    end
    assign dest_arst = (RST_ACTIVE_HIGH != 0) ? chain[DEST_SYNC_FF-1] : ~chain[DEST_SYNC_FF-1];
endmodule
`endif
