// Port-only checker for the register core (bound by p3_crc_engine_bind.sv).
`include "v_macros.svh"

module p3_crc_engine_checker (
    input logic        clk,
    input logic        rst,
    input logic        h_we,
    input logic        h_re,
    input logic [11:0] h_addr,
    input logic [31:0] h_wdata,
    input logic [31:0] h_rdata
);
    logic seen_rst = 1'b0;
    logic past_ok = 1'b0;
    always @(posedge clk) begin
        past_ok <= 1'b1;
        if (rst) seen_rst <= 1'b1;
    end

    // h_rdata holds until the next h_re (a read shows within 2 clocks)
    `V_SAME(A_rdata_hold, !h_re && !$past(h_re) && !$past(h_re, 2), h_rdata == $past(h_rdata)) // req: REQ-36

    `V_COVER(C_read_seen, h_re) // req: REQ-17
    `V_COVER(C_write_seen, h_we) // req: REQ-16
    `V_COVER(C_push4_b2b, h_we && h_addr[11:2] == 10'd5 && $past(h_we && h_addr[11:2] == 10'd5)) // req: REQ-12
    `V_COVER(C_init_write, h_we && h_addr[11:2] == 10'd4 && h_wdata[0]) // req: REQ-09
    `V_COVER(C_push_n_write, h_we && h_addr[11:2] == 10'd6) // req: REQ-06
    `V_COVER(C_unmapped_write, h_we && h_addr[11:2] > 10'd10) // req: REQ-37
endmodule
