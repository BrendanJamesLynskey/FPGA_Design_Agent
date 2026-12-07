// Lint-only stand-ins for the XPM macros this design instantiates (flow/lint.sh reads this folder); the real ones are Vivado macros.
// The repo's xpm_cdc_array_single simulation model does not lint under Verilator (delayed assignment to an array in a loop).
/* verilator lint_off UNUSEDPARAM */
/* verilator lint_off UNUSEDSIGNAL */
/* verilator lint_off DECLFILENAME */
module xpm_cdc_single #(parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0, parameter int SIM_ASSERT_CHK = 0,
                        parameter int SRC_INPUT_REG = 1) (
    input src_clk, input src_in, input dest_clk, output dest_out);
    logic [1:0] q;
    always_ff @(posedge dest_clk) q <= {q[0], src_in};
    assign dest_out = q[1];
endmodule
module xpm_cdc_array_single #(parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0, parameter int SIM_ASSERT_CHK = 0,
                              parameter int SRC_INPUT_REG = 1, parameter int WIDTH = 2) (
    input src_clk, input [WIDTH-1:0] src_in, input dest_clk, output [WIDTH-1:0] dest_out);
    logic [WIDTH-1:0] q0, q1;
    always_ff @(posedge dest_clk) begin q0 <= src_in; q1 <= q0; end
    assign dest_out = q1;
endmodule
