// Simulation models of the XPM CDC macros used by the design. Synthesis uses the real XPM.
`ifndef SYNTHESIS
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
    logic [DEST_SYNC_FF-1:0] q;
    initial q = '0;
    always_ff @(posedge dest_clk) q <= {q[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = q[DEST_SYNC_FF-1];
    wire unused_ok = &{1'b0, src_clk};
endmodule

module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 1,
    parameter int WIDTH          = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out
);
    logic [WIDTH-1:0] q [DEST_SYNC_FF];
    initial for (int i = 0; i < DEST_SYNC_FF; i++) q[i] = '0;
    always_ff @(posedge dest_clk) begin
        q[0] <= src_in;
        for (int i = 1; i < DEST_SYNC_FF; i++) q[i] <= q[i-1];
    end
    assign dest_out = q[DEST_SYNC_FF-1];
    wire unused_ok = &{1'b0, src_clk};
endmodule

module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF    = 4,
    parameter int INIT_SYNC_FF    = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    input  logic src_arst,
    input  logic dest_clk,
    output logic dest_arst
);
    // asserts asynchronously, releases after DEST_SYNC_FF clocks
    logic [DEST_SYNC_FF-1:0] q;
    wire  asserted = (RST_ACTIVE_HIGH != 0) ? src_arst : ~src_arst;
    wire  [DEST_SYNC_FF-1:0] aval = (RST_ACTIVE_HIGH != 0) ? {DEST_SYNC_FF{1'b1}} : '0;
    always_ff @(posedge dest_clk or posedge asserted) begin
        if (asserted) q <= aval;
        else          q <= {q[DEST_SYNC_FF-2:0], (RST_ACTIVE_HIGH != 0) ? 1'b0 : 1'b1};
    end
    assign dest_arst = q[DEST_SYNC_FF-1];
endmodule
`endif
