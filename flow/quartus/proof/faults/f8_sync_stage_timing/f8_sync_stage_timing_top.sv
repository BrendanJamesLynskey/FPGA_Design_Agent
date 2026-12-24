// f8_sync_stage_timing_top.sv: brief 368 seeded fault. a synchroniser whose second stage fails timing.
module f8_sync_stage_timing_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    output logic [0:0] LEDR
);
    logic [22:0] c = '0;
    always_ff @(posedge MAX10_CLK1_50) c <= c + 1'b1;
    logic s1 = 1'b0, s2 = 1'b0;
    always_ff @(posedge MAX10_CLK2_50) begin
        s1 <= c[22];
        s2 <= s1;
    end
    assign LEDR[0] = s2;
endmodule
