// f34_logic_before_synchroniser_top.sv: brief 458 seeded fault: logic between the source registers and a marked synchroniser: the and of two registers can pulse while they change.
module f34_logic_before_synchroniser_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    output logic [0:0] LEDR
);
    logic [22:0] c = '0;
    logic t_q = 1'b0, g_q = 1'b0;
    always_ff @(posedge MAX10_CLK1_50) begin
        c <= c + 1'b1;
        if (c[3:0] == '1) t_q <= ~t_q;
        if (c[4:0] == '1) g_q <= ~g_q;
    end
    (* altera_attribute = "-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *) logic s1 = 1'b0;
    (* altera_attribute = "-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *) logic s2 = 1'b0;
    always_ff @(posedge MAX10_CLK2_50) begin
        s1 <= t_q & g_q;
        s2 <= s1;
    end
    assign LEDR = s2;
endmodule
