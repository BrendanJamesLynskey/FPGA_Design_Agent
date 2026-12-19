// Simulation-only stand-ins for Xilinx primitives (Vivado supplies the real ones in synthesis).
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
    logic s_reg;
    logic [DEST_SYNC_FF-1:0] sync;
    always_ff @(posedge src_clk) s_reg <= src_in;
    logic d;
    assign d = (SRC_INPUT_REG != 0) ? s_reg : src_in;
    always_ff @(posedge dest_clk) sync <= {sync[DEST_SYNC_FF-2:0], d};
    assign dest_out = sync[DEST_SYNC_FF-1];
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
    logic [WIDTH-1:0] s_reg;
    logic [WIDTH-1:0] sync [DEST_SYNC_FF];
    logic [WIDTH-1:0] d;
    always_ff @(posedge src_clk) s_reg <= src_in;
    assign d = (SRC_INPUT_REG != 0) ? s_reg : src_in;
    always_ff @(posedge dest_clk) begin
        sync[0] <= d;
        for (int i = 1; i < DEST_SYNC_FF; i++) sync[i] <= sync[i-1];
    end
    assign dest_out = sync[DEST_SYNC_FF-1];
endmodule

module USR_ACCESSE2 (
    output logic [31:0] DATA,
    output logic        CFGCLK,
    output logic        DATAVALID
);
    assign DATA = 32'h0;
    assign CFGCLK = 1'b0;
    assign DATAVALID = 1'b0;
endmodule
`endif
