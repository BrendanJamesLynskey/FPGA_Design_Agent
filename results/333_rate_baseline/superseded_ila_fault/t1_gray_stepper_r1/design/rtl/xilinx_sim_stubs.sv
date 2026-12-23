// Simulation models of the two XPM macros used; synthesis uses the real macros.
`ifndef SYNTHESIS
module xpm_cdc_single #(
    parameter int DEST_SYNC_FF   = 2,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 0
) (
    input  logic src_clk,
    input  logic src_in,
    input  logic dest_clk,
    output logic dest_out
);
    logic [DEST_SYNC_FF-1:0] s = '0;
    always_ff @(posedge dest_clk) s <= {s[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = s[DEST_SYNC_FF-1];
    logic unused;
    assign unused = src_clk;
endmodule

// Active-low form only (RST_ACTIVE_HIGH = 0): asserts at once, releases after DEST_SYNC_FF clocks.
module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF    = 4,
    parameter int INIT_SYNC_FF    = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    input  logic dest_clk,
    input  logic src_arst,
    output logic dest_arst
);
    logic [DEST_SYNC_FF-1:0] s = '0;
    always_ff @(posedge dest_clk or negedge src_arst) begin
        if (!src_arst) s <= '0;
        else           s <= {s[DEST_SYNC_FF-2:0], 1'b1};
    end
    assign dest_arst = s[DEST_SYNC_FF-1];
endmodule
`endif
