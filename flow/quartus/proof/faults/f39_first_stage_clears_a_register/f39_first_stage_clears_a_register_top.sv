// f39_first_stage_clears_a_register_top.sv: brief 458 seeded fault. the first stage of a synchroniser, which may not have settled, also clears another register.
module f39_first_stage_clears_a_register_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    output logic [1:0] LEDR
);
    logic [22:0] c = '0;
    logic t_q = 1'b0;
    always_ff @(posedge MAX10_CLK1_50) begin
        c <= c + 1'b1;
        if (c[3:0] == '1) t_q <= ~t_q;
    end
    (* altera_attribute = "-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *) logic s1 = 1'b0;
    (* altera_attribute = "-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *) logic s2 = 1'b0;
    always_ff @(posedge MAX10_CLK2_50) begin
        s1 <= t_q;
        s2 <= s1;
    end
    logic x = 1'b0;
    always_ff @(posedge MAX10_CLK2_50 or posedge s1)
        if (s1) x <= 1'b0;
        else    x <= ~x;
    assign LEDR = {x, s2};
endmodule
