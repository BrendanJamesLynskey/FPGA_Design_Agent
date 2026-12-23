// Simulation-only stand-ins for Xilinx primitives used by jtag_bus and the core.
// Vivado supplies the real ones in synthesis (SYNTHESIS is defined there).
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
    logic [1:0] s = 2'b00;
    always_ff @(posedge dest_clk) s <= {s[0], src_in};
    assign dest_out = s[1];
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
    logic [WIDTH-1:0] s0 = '0;
    logic [WIDTH-1:0] s1 = '0;
    always_ff @(posedge dest_clk) begin
        s0 <= src_in;
        s1 <= s0;
    end
    assign dest_out = s1;
endmodule

// USR_ACCESSE2: the bitstream's USR_ACCESS word (0 in simulation). DATAVALID is left out here
// and not connected in the core.
module USR_ACCESSE2 (
    output logic        CFGCLK,
    output logic [31:0] DATA
);
    assign CFGCLK = 1'b0;
    assign DATA   = 32'h0;
endmodule
`endif
