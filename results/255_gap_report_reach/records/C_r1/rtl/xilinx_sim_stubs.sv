`ifndef SYNTHESIS
module xpm_cdc_single #(
    parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0, parameter int SRC_INPUT_REG = 1
) (
    input  logic src_clk, input logic src_in, input logic dest_clk, output logic dest_out
);
    logic [3:0] s = 4'd0;
    always_ff @(posedge dest_clk) s <= {s[2:0], src_in};
    assign dest_out = s[DEST_SYNC_FF-1];
    wire unused = &{1'b0, src_clk};
endmodule

module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0, parameter int SRC_INPUT_REG = 1, parameter int WIDTH = 2
) (
    input  logic src_clk, input logic [WIDTH-1:0] src_in, input logic dest_clk,
    output logic [WIDTH-1:0] dest_out
);
    logic [WIDTH-1:0] s0 = '0, s1 = '0;
    always_ff @(posedge dest_clk) begin s0 <= src_in; s1 <= s0; end
    assign dest_out = s1;
    wire unused = &{1'b0, src_clk};
endmodule

// Asynchronous assert, synchronous release (active-high reset).
module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0, parameter int RST_ACTIVE_HIGH = 0
) (
    input  logic src_arst, input logic dest_clk, output logic dest_arst
);
    logic [3:0] s = 4'hF;
    always_ff @(posedge dest_clk or posedge src_arst) begin
        if (src_arst) s <= 4'hF;
        else          s <= {s[2:0], 1'b0};
    end
    assign dest_arst = s[DEST_SYNC_FF-1];
endmodule

module MMCME4_ADV #(
    parameter real CLKFBOUT_MULT_F = 5.0, parameter real CLKIN1_PERIOD = 0.0,
    parameter int DIVCLK_DIVIDE = 1, parameter real CLKOUT0_DIVIDE_F = 1.0
) (
    input  logic CLKIN1, input logic CLKFBIN, input logic RST, input logic PWRDWN,
    output logic CLKOUT0, output logic CLKFBOUT, output logic LOCKED
);
    /* verilator lint_off SYNCASYNCNET */
    logic [3:0] n = 4'd0;
    /* verilator lint_on SYNCASYNCNET */
    always_ff @(posedge CLKIN1) if (n != 4'hF) n <= n + 4'd1;
    assign CLKOUT0 = CLKIN1;
    assign CLKFBOUT = CLKIN1;
    assign LOCKED = (n == 4'hF) && !RST;
    wire unused = &{1'b0, CLKFBIN, PWRDWN};
endmodule

module BUFG (input logic I, output logic O);
    assign O = I;
endmodule

module USR_ACCESSE2 (output logic [31:0] DATA, output logic DATAVALID, output logic CFGCLK);
    assign DATA = 32'hA5C31234;
    assign DATAVALID = 1'b1;
    assign CFGCLK = 1'b0;
endmodule
`endif
