// f37_synchroniser_not_identified_top.sv: brief 458 seeded fault. a two-stage synchroniser with a synchronous reset and no mark, which the timing analyser does not recognise, so nothing is known about its failure rate.
module f37_synchroniser_not_identified_top (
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
    logic [3:0] por = '0;
    logic rst = 1'b1;
    always_ff @(posedge MAX10_CLK2_50) begin
        if (por != '1) por <= por + 1'b1;
        rst <= (por != '1);
    end
    logic s1 = 1'b0;
    logic s2 = 1'b0;
    always_ff @(posedge MAX10_CLK2_50) begin
        s1 <= rst ? 1'b0 : t_q;
        s2 <= rst ? 1'b0 : s1;
    end
    assign LEDR = s2;
endmodule
