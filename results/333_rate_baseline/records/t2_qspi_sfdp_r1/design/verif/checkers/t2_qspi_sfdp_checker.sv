// Port-only checker for t2_qspi_sfdp_top, bound into the top.
`include "v_macros.svh"

module t2_qspi_sfdp_checker (
    input wire clk,
    input wire rstn,
    input wire csn,
    input wire dq2,
    input wire dq3
);
    wire rst = ~rstn;
    reg seen_rst = 1'b0;
    reg past_ok = 1'b0;
    always @(posedge clk) begin
        past_ok <= 1'b1;
        if (rst) seen_rst <= 1'b1;
    end

    // req: REQ-06
    `V_SAME(A_dq2_low, 1'b1, dq2 == 1'b0)
    // req: REQ-07
    `V_SAME(A_dq3_high, 1'b1, dq3 == 1'b1)
    // req: REQ-25
    `V_RST(A_rst_csn_high, csn == 1'b1)
    // req: REQ-25
    `V_COVER(C_csn_low, csn == 1'b0)
    // req: REQ-25
    `V_COVER(C_csn_high, csn == 1'b1)
endmodule

bind t2_qspi_sfdp_top t2_qspi_sfdp_checker u_t2_chk (
    .clk(CLK100MHZ),
    .rstn(CPU_RESETN),
    .csn(QSPI_CSN),
    .dq2(QSPI_DQ2),
    .dq3(QSPI_DQ3)
);
