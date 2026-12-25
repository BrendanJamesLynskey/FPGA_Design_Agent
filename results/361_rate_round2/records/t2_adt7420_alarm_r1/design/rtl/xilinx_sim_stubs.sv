// Simulation stand-ins for the two XPM macros the design uses. Synthesis uses the real macros.
`ifndef SYNTHESIS

module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF    = 4,
    parameter int INIT_SYNC_FF    = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    input  logic dest_clk,
    input  logic src_arst,
    output logic dest_arst
);
    localparam logic ACT = (RST_ACTIVE_HIGH != 0);
    logic [DEST_SYNC_FF-1:0] sr = {DEST_SYNC_FF{ACT}};
    wire arst = ACT ? src_arst : ~src_arst;

    // asserts at once, releases on the clock
    always_ff @(posedge dest_clk or posedge arst) begin
        if (arst) sr <= {DEST_SYNC_FF{ACT}};
        else      sr <= {sr[DEST_SYNC_FF-2:0], ~ACT};
    end
    assign dest_arst = sr[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_single #(
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 1
) (
    input  logic src_clk,
    input  logic src_in,
    input  logic dest_clk,
    output logic dest_out
);
    logic [DEST_SYNC_FF-1:0] sr = {DEST_SYNC_FF{1'b1}};
    always_ff @(posedge dest_clk) sr <= {sr[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = sr[DEST_SYNC_FF-1];
endmodule

`endif
