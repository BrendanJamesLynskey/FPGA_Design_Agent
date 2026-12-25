// Port-only checker for the register port of p4_fir_dsp_core.
`include "v_macros.svh"

module p4_fir_dsp_checker (
    input logic        clk,
    input logic        rst,
    input logic        h_we,
    input logic        h_re,
    input logic [11:0] h_addr,
    input logic [31:0] h_wdata,
    input logic [31:0] h_rdata
);
    logic seen_rst = 1'b0;
    logic past_ok  = 1'b0;
    logic re_d     = 1'b0;
    logic re_dd    = 1'b0;

    always @(posedge clk) begin
        if (rst) seen_rst <= 1'b1;
        past_ok <= 1'b1;
        re_d    <= h_re;
        re_dd   <= re_d;
    end

    // h_rdata holds its value until the next h_re (two clocks of read latency allowed)
    `V_NEXT(A_rdata_hold, !h_re && !re_d && !re_dd, h_rdata == $past(h_rdata)) // req: REQ-53, REQ-25

    `V_COVER(C_read_issued, h_re && !re_d)                                    // req: REQ-25
    `V_COVER(C_scratch_write, h_we && h_addr == 12'h008 && h_wdata != 32'h0)   // req: REQ-29
    `V_COVER(C_rdata_hold_window, !h_re && !re_d && !re_dd && h_rdata != 32'h0) // req: REQ-53
endmodule
