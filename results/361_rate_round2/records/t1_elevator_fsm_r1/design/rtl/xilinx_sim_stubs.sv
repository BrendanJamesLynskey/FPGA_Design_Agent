// Simulation models of the XPM macros used by the design. Synthesis uses the real macros.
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
    logic                    arst_act;
    assign arst_act = (RST_ACTIVE_HIGH != 0) ? src_arst : ~src_arst;
    always_ff @(posedge dest_clk or posedge arst_act) begin
        if (arst_act) q <= {DEST_SYNC_FF{(RST_ACTIVE_HIGH != 0)}};
        else          q <= {q[DEST_SYNC_FF-2:0], (RST_ACTIVE_HIGH == 0)};
    end
    assign dest_arst = q[DEST_SYNC_FF-1];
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
    logic [WIDTH-1:0] s1, s2;
    always_ff @(posedge dest_clk) begin
        s1 <= src_in;
        s2 <= s1;
    end
    assign dest_out = s2;
endmodule
`endif
