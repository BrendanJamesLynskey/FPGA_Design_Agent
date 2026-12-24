// f4_bound_cut_by_group_top.sv: brief 368 seeded fault. a Gray bus bounded by set_max_delay and set_max_skew and also grouped asynchronous.
module f4_bound_cut_by_group_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    output logic [3:0] LEDR
);
    logic [3:0] bin = '0, gray_q = '0;
    logic [3:0] s1 = '0, s2 = '0;
    always_ff @(posedge MAX10_CLK1_50) begin
        bin    <= bin + 4'd1;
        gray_q <= bin ^ (bin >> 1);
    end
    always_ff @(posedge MAX10_CLK2_50) begin
        s1 <= gray_q;
        s2 <= s1;
    end
    assign LEDR = s2;
endmodule
