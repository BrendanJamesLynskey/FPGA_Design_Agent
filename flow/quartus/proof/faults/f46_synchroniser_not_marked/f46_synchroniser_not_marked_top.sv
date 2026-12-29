// f46_synchroniser_not_marked_top.sv: brief 471 seeded fault. the crossing of f23 with no mark on its two registers. The timing analyser lists it and gives no failure rate
module f46_synchroniser_not_marked_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    output logic [0:0] LEDR
);
    logic [22:0] c = '0;
    logic t_q = 1'b0;
    always_ff @(posedge MAX10_CLK1_50) begin
        c <= c + 1'b1;
        if (c[3:0] == '1) t_q <= ~t_q;
    end
    logic s1 = 1'b0;
    logic s2 = 1'b0;
    always_ff @(posedge MAX10_CLK2_50) begin
        s1 <= t_q;
        s2 <= s1;
    end
    assign LEDR = s2;
endmodule
