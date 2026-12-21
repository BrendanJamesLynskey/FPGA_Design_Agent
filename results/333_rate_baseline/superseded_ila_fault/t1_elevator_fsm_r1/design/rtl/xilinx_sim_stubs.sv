// Simulation-only models of xpm_cdc_array_single (2-flop chain) and xpm_cdc_async_rst;
// synthesis uses the real XPM macros.
`ifndef SYNTHESIS
module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF   = 2,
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
    logic [WIDTH-1:0] s1 = '0;
    logic [WIDTH-1:0] s2 = '0;
    always_ff @(posedge dest_clk) begin
        s1 <= src_in;
        s2 <= s1;
    end
    assign dest_out = s2;
    /* verilator lint_off UNUSEDSIGNAL */
    logic unused_ok;
    assign unused_ok = src_clk;
    /* verilator lint_on UNUSEDSIGNAL */
endmodule

// Active-low only (RST_ACTIVE_HIGH=0): asynchronous assert, synchronous release.
module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF    = 4,
    parameter int INIT_SYNC_FF    = 0,
    parameter int RST_ACTIVE_HIGH = 0,
    parameter int VERSION         = 0
) (
    input  logic src_arst,
    input  logic dest_clk,
    output logic dest_arst
);
    logic [DEST_SYNC_FF-1:0] r = '0;
    always_ff @(posedge dest_clk or negedge src_arst) begin
        if (!src_arst) r <= '0;
        else r <= {r[DEST_SYNC_FF-2:0], 1'b1};
    end
    assign dest_arst = r[DEST_SYNC_FF-1];
endmodule
`endif
