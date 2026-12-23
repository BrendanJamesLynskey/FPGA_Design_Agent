// Simulation-only stand-ins for the Xilinx primitives and XPM macros the design uses.
// Vivado supplies the real ones in synthesis (SYNTHESIS is defined there).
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
    logic src_q;
    logic [DEST_SYNC_FF-1:0] sr = '0;
    if (SRC_INPUT_REG != 0) begin : g_src
        always_ff @(posedge src_clk) src_q <= src_in;
    end else begin : g_nosrc
        assign src_q = src_in;
    end
    always_ff @(posedge dest_clk) sr <= {sr[DEST_SYNC_FF-2:0], src_q};
    assign dest_out = sr[DEST_SYNC_FF-1];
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
    logic [WIDTH-1:0] src_q;
    logic [WIDTH-1:0] sr [DEST_SYNC_FF];
    if (SRC_INPUT_REG != 0) begin : g_src
        always_ff @(posedge src_clk) src_q <= src_in;
    end else begin : g_nosrc
        assign src_q = src_in;
    end
    always_ff @(posedge dest_clk) begin
        sr[0] <= src_q;
        for (int i = 1; i < DEST_SYNC_FF; i++) sr[i] <= sr[i-1];
    end
    assign dest_out = sr[DEST_SYNC_FF-1];
endmodule

// GT reference clock buffer: ODIV2 equals O (divide by 1) in the default setting.
module IBUFDS_GTE4 (
    input  logic I,
    input  logic IB,
    input  logic CEB,
    output logic O,
    output logic ODIV2
);
    assign O     = CEB ? 1'b0 : (I & ~IB);
    assign ODIV2 = O;
endmodule

module BUFG_GT (
    input  logic       I,
    input  logic       CE,
    input  logic       CEMASK,
    input  logic       CLR,
    input  logic       CLRMASK,
    input  logic [2:0] DIV,
    output logic       O
);
    assign O = (CE && !CLR) ? I : 1'b0;
endmodule
`endif
