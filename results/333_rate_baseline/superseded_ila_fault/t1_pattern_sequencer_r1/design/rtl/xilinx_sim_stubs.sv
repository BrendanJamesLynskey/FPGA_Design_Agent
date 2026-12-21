// Simulation models of the XPM macros used by the top. Synthesis uses the real XPM.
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
    localparam logic ACT = (RST_ACTIVE_HIGH != 0);

    always_ff @(posedge dest_clk or posedge src_arst or negedge src_arst) begin
        if (src_arst == ACT) q <= {DEST_SYNC_FF{ACT}};
        else                 q <= {q[DEST_SYNC_FF-2:0], ~ACT};
    end

    assign dest_arst = q[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_single #(
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 1
) (
    output logic dest_out,
    input  logic dest_clk,
    input  logic src_clk,
    input  logic src_in
);
    logic [DEST_SYNC_FF-1:0] q = '0;

    always_ff @(posedge dest_clk) q <= {q[DEST_SYNC_FF-2:0], src_in};

    assign dest_out = q[DEST_SYNC_FF-1];
endmodule
`endif
