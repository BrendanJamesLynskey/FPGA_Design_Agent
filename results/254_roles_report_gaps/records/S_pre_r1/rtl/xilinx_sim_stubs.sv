`ifndef SYNTHESIS
// Simulation-only stand-ins for Xilinx primitives (Vivado supplies the real ones).
/* verilator lint_off SYNCASYNCNET */
module xpm_cdc_single #(parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0,
                        parameter int SIM_ASSERT_CHK = 0, parameter int SRC_INPUT_REG = 1) (
    input  logic src_clk, input logic src_in, input logic dest_clk, output logic dest_out);
    logic [DEST_SYNC_FF-1:0] q;
    always_ff @(posedge dest_clk) q <= {q[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = q[DEST_SYNC_FF-1];
    /* verilator lint_off UNUSEDSIGNAL */
    logic unused_clk;
    assign unused_clk = src_clk;
    /* verilator lint_on UNUSEDSIGNAL */
endmodule

module xpm_cdc_array_single #(parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0,
                              parameter int SIM_ASSERT_CHK = 0, parameter int SRC_INPUT_REG = 1,
                              parameter int WIDTH = 2) (
    input  logic src_clk, input logic [WIDTH-1:0] src_in, input logic dest_clk,
    output logic [WIDTH-1:0] dest_out);
    logic [WIDTH-1:0] q [DEST_SYNC_FF];
    always_ff @(posedge dest_clk) begin
        q[0] <= src_in;
        for (int i = 1; i < DEST_SYNC_FF; i++) q[i] <= q[i-1];
    end
    assign dest_out = q[DEST_SYNC_FF-1];
    /* verilator lint_off UNUSEDSIGNAL */
    logic unused_clk;
    assign unused_clk = src_clk;
    /* verilator lint_on UNUSEDSIGNAL */
endmodule

module xpm_cdc_async_rst #(parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0,
                           parameter int RST_ACTIVE_HIGH = 0) (
    input logic dest_clk, input logic src_arst, output logic dest_arst);
    localparam logic ACT = (RST_ACTIVE_HIGH != 0);
    logic [DEST_SYNC_FF-1:0] q;
    logic arst_act;
    assign arst_act = (src_arst == ACT);
    always_ff @(posedge dest_clk or posedge arst_act) begin
        if (arst_act) q <= {DEST_SYNC_FF{ACT}};
        else q <= {q[DEST_SYNC_FF-2:0], ~ACT};
    end
    assign dest_arst = q[DEST_SYNC_FF-1];
endmodule

module BUFG (input logic I, output logic O);
    assign O = I;
endmodule

module MMCME4_ADV #(parameter real CLKFBOUT_MULT_F = 5.0, parameter int DIVCLK_DIVIDE = 1,
                    parameter real CLKOUT0_DIVIDE_F = 1.0, parameter real CLKIN1_PERIOD = 10.0) (
    input logic CLKIN1, input logic CLKFBIN, output logic CLKFBOUT, output logic CLKOUT0,
    output logic LOCKED);
    logic [3:0] cnt;
    logic clk_r;
    initial begin clk_r = 1'b0; cnt = 4'd0; end
    always #3.2 clk_r = ~clk_r;
    assign CLKOUT0 = clk_r;
    assign CLKFBOUT = CLKIN1;
    always_ff @(posedge CLKIN1) if (cnt != 4'd15) cnt <= cnt + 4'd1;
    assign LOCKED = (cnt == 4'd15);
    /* verilator lint_off UNUSEDSIGNAL */
    logic unused_s;
    assign unused_s = CLKFBIN;
    /* verilator lint_on UNUSEDSIGNAL */
endmodule

module USR_ACCESSE2 (output logic [31:0] DATA, output logic DATAVALID);
    assign DATA = 32'h0;
    assign DATAVALID = 1'b1;
endmodule
/* verilator lint_on SYNCASYNCNET */
`endif
