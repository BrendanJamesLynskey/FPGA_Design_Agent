// p3_clk_gen is no longer used: the MMCM and BUFGs sit in p3_crc_engine_top so the clock network is declared there.
module p3_clk_gen (
    input  logic clk25,
    output logic locked
);
    assign locked = clk25;
endmodule
