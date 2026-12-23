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
    localparam logic ACT = (RST_ACTIVE_HIGH != 0);
    logic a;
    logic [DEST_SYNC_FF-1:0] ff;
    assign a = (src_arst == ACT);
    always_ff @(posedge dest_clk or posedge a) begin
        if (a) ff <= '1;
        else   ff <= {ff[DEST_SYNC_FF-2:0], 1'b0};
    end
    // ff top bit is 1 while asserted; output is the active level then
    assign dest_arst = ff[DEST_SYNC_FF-1] ? ACT : ~ACT;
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
    logic [WIDTH-1:0] ff [DEST_SYNC_FF];
    always_ff @(posedge dest_clk) begin
        ff[0] <= src_in;
        for (int i = 1; i < DEST_SYNC_FF; i++) ff[i] <= ff[i-1];
    end
    assign dest_out = ff[DEST_SYNC_FF-1];
endmodule
`endif
