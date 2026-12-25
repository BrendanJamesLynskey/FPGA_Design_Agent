// Simulation-only stand-ins for Xilinx primitives and XPM macros (Vivado supplies the real ones).
`ifndef SYNTHESIS
module USR_ACCESSE2 (
    output logic [31:0] DATA,
    output logic        DATAVALID,
    output logic        CFGCLK
);
    assign DATA = 32'd0;
    assign DATAVALID = 1'b1;
    assign CFGCLK = 1'b0;
endmodule

module BUFG (input logic I, output logic O);
    assign O = I;
endmodule

module MMCME4_ADV #(
    parameter string BANDWIDTH = "OPTIMIZED",
    parameter real CLKIN1_PERIOD = 10.0,
    parameter real CLKFBOUT_MULT_F = 5.0,
    parameter int DIVCLK_DIVIDE = 1,
    parameter real CLKOUT0_DIVIDE_F = 1.0
) (
    input  logic CLKIN1,
    input  logic CLKIN2,
    input  logic CLKINSEL,
    input  logic CLKFBIN,
    output logic CLKFBOUT,
    output logic CLKOUT0,
    output logic LOCKED,
    input  logic PWRDWN,
    input  logic RST
);
    assign CLKFBOUT = CLKIN1;
    assign CLKOUT0 = CLKIN1;
    assign LOCKED = 1'b1;
endmodule

module xpm_cdc_single #(
    parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0, parameter int SRC_INPUT_REG = 1
) (
    input logic src_clk, input logic src_in, input logic dest_clk, output logic dest_out
);
    logic [DEST_SYNC_FF-1:0] s = '0;
    always_ff @(posedge dest_clk) s <= {s[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = s[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0, parameter int SRC_INPUT_REG = 1, parameter int WIDTH = 2
) (
    input logic src_clk, input logic [WIDTH-1:0] src_in, input logic dest_clk,
    output logic [WIDTH-1:0] dest_out
);
    logic [WIDTH-1:0] s [DEST_SYNC_FF];
    always_ff @(posedge dest_clk) begin
        s[0] <= src_in;
        for (int i = 1; i < DEST_SYNC_FF; i++) s[i] <= s[i-1];
    end
    assign dest_out = s[DEST_SYNC_FF-1];
endmodule

// active-low reset only (the one use in this design)
module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0, parameter int RST_ACTIVE_HIGH = 0
) (
    input logic src_arst, input logic dest_clk, output logic dest_arst
);
    logic [DEST_SYNC_FF-1:0] s = '0;
    always_ff @(posedge dest_clk or negedge src_arst) begin
        if (!src_arst) s <= '0;
        else s <= {s[DEST_SYNC_FF-2:0], 1'b1};
    end
    assign dest_arst = s[DEST_SYNC_FF-1];
endmodule
`endif
