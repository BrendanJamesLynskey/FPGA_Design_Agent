// Simulation-only stand-ins for the XPM macros used by data/jtag_bus.sv. Vivado supplies the real ones in synthesis.
`ifndef SYNTHESIS
module xpm_cdc_single #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG = 1
) (
    input  logic src_clk,
    input  logic src_in,
    input  logic dest_clk,
    output logic dest_out
);
    logic [DEST_SYNC_FF-1:0] sr = '0;
    always_ff @(posedge dest_clk) sr <= {sr[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = sr[DEST_SYNC_FF-1];
    wire unused_ok = &{1'b0, src_clk, INIT_SYNC_FF[0], SIM_ASSERT_CHK[0], SRC_INPUT_REG[0]};
endmodule

module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG = 1,
    parameter int WIDTH = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out
);
    logic [WIDTH-1:0] sr [DEST_SYNC_FF];
    always_ff @(posedge dest_clk) begin
        sr[0] <= src_in;
        for (int i = 1; i < DEST_SYNC_FF; i++) sr[i] <= sr[i-1];
    end
    assign dest_out = sr[DEST_SYNC_FF-1];
    wire unused_ok = &{1'b0, src_clk, INIT_SYNC_FF[0], SIM_ASSERT_CHK[0], SRC_INPUT_REG[0]};
endmodule
`endif
