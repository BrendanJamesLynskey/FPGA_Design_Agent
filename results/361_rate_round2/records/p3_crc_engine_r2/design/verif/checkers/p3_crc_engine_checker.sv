// Port-only checker for p3_crc_engine_core (bound by p3_crc_engine_checker_bind.sv).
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
    logic re_d1 = 1'b0, re_d2 = 1'b0, push4_d1 = 1'b0;
    logic [31:0] rdata_d1 = 32'd0;

    always @(posedge clk) begin
        past_ok  <= 1'b1;
        if (rst) seen_rst <= 1'b1;
        re_d1    <= h_re;
        re_d2    <= re_d1;
        rdata_d1 <= h_rdata;
        push4_d1 <= h_we && (h_addr == 12'h014);
    end

    wire mapped = (h_addr == 12'h000) || (h_addr == 12'h004) || (h_addr == 12'h008) ||
                  (h_addr == 12'h010) || (h_addr == 12'h014) || (h_addr == 12'h018) ||
                  (h_addr == 12'h01C) || (h_addr == 12'h020) || (h_addr == 12'h024) ||
                  (h_addr == 12'h028);

    // h_rdata holds until the next h_re (a read may change it up to 2 clocks later).
    `V_SAME(A_rdata_hold, !re_d1 && !re_d2, h_rdata == rdata_d1) // req: REQ-18

    `V_COVER(C_push4_write, h_we && h_addr == 12'h014)            // req: REQ-09
    `V_COVER(C_push4_b2b, h_we && h_addr == 12'h014 && push4_d1)  // req: REQ-05
    `V_COVER(C_pushn_write, h_we && h_addr == 12'h018)            // req: REQ-10
    `V_COVER(C_init_write, h_we && h_addr == 12'h010 && h_wdata[0]) // req: REQ-37
    `V_COVER(C_tail_write, h_we && h_addr == 12'h01C)             // req: REQ-12
    `V_COVER(C_scratch_write, h_we && h_addr == 12'h008)          // req: REQ-24
    `V_COVER(C_read_crc, h_re && h_addr == 12'h020)               // req: REQ-01
    `V_COVER(C_read_unmapped, h_re && !mapped)                    // req: REQ-19
    `V_COVER(C_write_unmapped, h_we && !mapped)                   // req: REQ-20
endmodule
