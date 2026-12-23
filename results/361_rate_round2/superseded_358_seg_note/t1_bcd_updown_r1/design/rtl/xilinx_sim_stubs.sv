// Simulation models of the XPM CDC macros used by the design (synthesis uses the real ones).
`ifndef SYNTHESIS
module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF    = 4,
    parameter int INIT_SYNCH_FF   = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    output logic dest_arst,
    input  logic dest_clk,
    input  logic src_arst
);
    logic [DEST_SYNC_FF-1:0] q;
    localparam logic ACT = (RST_ACTIVE_HIGH != 0);
    wire asserted = (src_arst == ACT);
    always_ff @(posedge dest_clk or posedge asserted) begin
        if (asserted) q <= {DEST_SYNC_FF{ACT}};
        else          q <= {q[DEST_SYNC_FF-2:0], ~ACT};
    end
    assign dest_arst = q[DEST_SYNC_FF-1];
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
    logic [DEST_SYNC_FF-1:0] q;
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
    always_ff @(posedge dest_clk) begin
        q[0] <= src_in;
        for (int i = 1; i < DEST_SYNC_FF; i++) q[i] <= q[i-1];
    end
    assign dest_out = q[DEST_SYNC_FF-1];
    wire unused_ok = &{1'b0, src_clk};
endmodule
`endif
