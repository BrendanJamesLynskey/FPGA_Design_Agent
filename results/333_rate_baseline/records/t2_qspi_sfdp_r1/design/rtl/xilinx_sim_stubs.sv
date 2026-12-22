// Simulation stand-ins for the Xilinx primitives this design uses. Synthesis uses the real ones.
// Only the ports the design connects are modelled.
`ifndef SYNTHESIS
module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF    = 4,
    parameter int INIT_SYNC_FF    = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    output logic dest_arst,
    input  logic dest_clk,
    input  logic src_arst
);
    logic [DEST_SYNC_FF-1:0] q;
    wire  asserted = (RST_ACTIVE_HIGH != 0) ? src_arst : ~src_arst;
    localparam logic ACT = (RST_ACTIVE_HIGH != 0) ? 1'b1 : 1'b0;
    always_ff @(posedge dest_clk or posedge asserted) begin
        if (asserted) q <= {DEST_SYNC_FF{ACT}};
        else          q <= {q[DEST_SYNC_FF-2:0], ~ACT};
    end
    assign dest_arst = q[DEST_SYNC_FF-1];
endmodule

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
    logic [DEST_SYNC_FF-1:0] q;
    always_ff @(posedge dest_clk) q <= {q[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = q[DEST_SYNC_FF-1];
endmodule

module STARTUPE2 #(
    parameter int PROG_USR = 0,
    parameter real SIM_CCLK_FREQ = 0.0
) (
    input logic USRCCLKO,
    input logic USRCCLKTS,
    input logic USRDONEO,
    input logic USRDONETS
);
endmodule
`endif
