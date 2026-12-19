// run_ctrl: the clock-domain crossings of the run control, and nothing else (no registers of its own).
//   h1: clk -> clk_dsp, command {clear, run count[10:0]} (four-phase handshake, so a command is never lost
//       and never a pulse crossing)
//   h2: clk_dsp -> clk, run-done snapshot (SAT_COUNT) (four-phase handshake)
//   rst_dsp: reset for the clk_dsp domain, asserted asynchronously, released synchronously to clk_dsp
module run_ctrl (
    input  logic        clk,
    input  logic        clk_dsp,
    input  logic        rst,
    // command, source side (clk)
    input  logic [11:0] cmd_in,
    input  logic        cmd_send,
    output logic        cmd_rcv,
    // command, destination side (clk_dsp)
    output logic [11:0] cmd_out,
    output logic        cmd_req,
    // done snapshot, source side (clk_dsp)
    input  logic [31:0] done_in,
    input  logic        done_send,
    output logic        done_rcv,
    // done snapshot, destination side (clk)
    output logic [31:0] done_out,
    output logic        done_req,
    output logic        rst_dsp
);
    xpm_cdc_handshake #(
        .DEST_EXT_HSK(0), .DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_SYNC_FF(4), .WIDTH(12)
    ) u_cmd (
        .src_clk(clk), .src_in(cmd_in), .src_send(cmd_send), .src_rcv(cmd_rcv),
        .dest_clk(clk_dsp), .dest_out(cmd_out), .dest_req(cmd_req), .dest_ack(1'b0)
    );

    xpm_cdc_handshake #(
        .DEST_EXT_HSK(0), .DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_SYNC_FF(4), .WIDTH(32)
    ) u_done (
        .src_clk(clk_dsp), .src_in(done_in), .src_send(done_send), .src_rcv(done_rcv),
        .dest_clk(clk), .dest_out(done_out), .dest_req(done_req), .dest_ack(1'b0)
    );

    xpm_cdc_async_rst #(
        .DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)
    ) u_rst (
        .dest_clk(clk_dsp), .src_arst(rst), .dest_arst(rst_dsp)
    );
endmodule
