// f20_logic_between_stages_top.sv: brief 458 seeded fault. logic between the two stages of an unmarked synchroniser.
module f20_logic_between_stages_top (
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
    logic s1 = 1'b0, s2 = 1'b0, en = 1'b0;
    always_ff @(posedge MAX10_CLK2_50) begin
        en <= ~en;
        s1 <= t_q;
        s2 <= en ? s1 : s2;       // the second stage waits for en: the analyser finds no chain here, so nothing says how long s1 may settle
    end
    assign LEDR = s2;
endmodule
