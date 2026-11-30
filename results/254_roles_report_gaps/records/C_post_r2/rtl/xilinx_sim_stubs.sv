`ifndef SYNTHESIS
module xpm_cdc_single #(parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0, parameter int SRC_INPUT_REG = 1) (
    input logic src_clk, input logic src_in, input logic dest_clk, output logic dest_out);
    logic [3:0] s = 4'd0;
    always_ff @(posedge dest_clk) s <= {s[2:0], src_in};
    assign dest_out = s[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_array_single #(parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0, parameter int SRC_INPUT_REG = 1, parameter int WIDTH = 2) (
    input logic src_clk, input logic [WIDTH-1:0] src_in, input logic dest_clk,
    output logic [WIDTH-1:0] dest_out);
    logic [WIDTH-1:0] s0 = '0;
    logic [WIDTH-1:0] s1 = '0;
    always_ff @(posedge dest_clk) begin s0 <= src_in; s1 <= s0; end
    assign dest_out = s1;
endmodule

module xpm_cdc_async_rst #(parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0,
    parameter int RST_ACTIVE_HIGH = 0) (
    input logic src_arst, input logic dest_clk, output logic dest_arst);
    logic [3:0] s = '1;
    always_ff @(posedge dest_clk or posedge src_arst)
        if (src_arst) s <= '1; else s <= {s[2:0], 1'b0};
    assign dest_arst = s[DEST_SYNC_FF-1];
endmodule

module USR_ACCESSE2 (output logic [31:0] DATA, output logic CFGCLK, output logic DATAVALID);
    assign DATA = 32'd0;
    assign CFGCLK = 1'b0;
    assign DATAVALID = 1'b0;
endmodule

module BUFG (input logic I, output logic O);
    assign O = I;
endmodule

module MMCME4_ADV #(parameter real CLKIN1_PERIOD = 10.0, parameter real CLKFBOUT_MULT_F = 5.0,
    parameter int DIVCLK_DIVIDE = 1, parameter real CLKOUT0_DIVIDE_F = 1.0) (
    input logic CLKIN1, input logic CLKFBIN, input logic RST, input logic PWRDWN,
    output logic CLKOUT0, output logic CLKFBOUT, output logic LOCKED);
    logic [3:0] cnt = 4'd0;
    logic       lk = 1'b0;
    assign CLKOUT0 = CLKIN1;
    assign CLKFBOUT = CLKIN1;
    always_ff @(posedge CLKIN1) begin
        if (cnt != 4'd15) cnt <= cnt + 4'd1;
        lk <= (cnt == 4'd15) && !RST && !PWRDWN && CLKFBIN;
    end
    assign LOCKED = lk;
endmodule
`endif
