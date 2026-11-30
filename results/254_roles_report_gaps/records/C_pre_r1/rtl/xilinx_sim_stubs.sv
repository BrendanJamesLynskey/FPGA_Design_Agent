`ifndef SYNTHESIS
module xpm_cdc_single #(
    parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0, parameter int SRC_INPUT_REG = 1
) (
    input  logic src_clk, input logic src_in, input logic dest_clk, output logic dest_out
);
    logic [3:0] sr;
    always_ff @(posedge dest_clk) sr <= {sr[2:0], src_in};
    assign dest_out = sr[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0, parameter int SRC_INPUT_REG = 1, parameter int WIDTH = 2
) (
    input  logic src_clk, input logic [WIDTH-1:0] src_in, input logic dest_clk, output logic [WIDTH-1:0] dest_out
);
    logic [WIDTH-1:0] s1, s2;
    always_ff @(posedge dest_clk) begin s1 <= src_in; s2 <= s1; end
    assign dest_out = s2;
endmodule

module MMCME4_BASE #(
    parameter real CLKIN1_PERIOD = 40.0, parameter int DIVCLK_DIVIDE = 1,
    parameter real CLKFBOUT_MULT_F = 50.0, parameter real CLKOUT0_DIVIDE_F = 8.0
) (
    input logic CLKIN1, input logic CLKFBIN, input logic RST, input logic PWRDWN,
    output logic CLKOUT0, output logic CLKFBOUT, output logic LOCKED
);
    assign CLKOUT0 = CLKIN1;
    assign CLKFBOUT = CLKIN1;
    assign LOCKED = ~RST;
endmodule

module BUFG (input logic I, output logic O);
    assign O = I;
endmodule

module USR_ACCESSE2 (output logic [31:0] DATA, output logic DATAVALID, output logic CFGCLK);
    assign DATA = 32'd0;
    assign DATAVALID = 1'b0;
    assign CFGCLK = 1'b0;
endmodule
`endif
