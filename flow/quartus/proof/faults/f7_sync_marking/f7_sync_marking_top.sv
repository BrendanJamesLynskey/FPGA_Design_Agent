// f7_sync_marking_top.sv: brief 368 seeded fault. crossing synchronisers marked and unmarked, and a pin chain behind a false path.
module f7_sync_marking_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    input  logic [0:0] SW,
    output logic [2:0] LEDR
);
    logic t_q = 1'b0, v_q = 1'b0;               // one source per chain, so that no two registers are merged
    logic [22:0] c = '0;
    always_ff @(posedge MAX10_CLK1_50) begin
        c <= c + 1'b1;
        if (c == '1) t_q <= ~t_q;
        if (c[21:0] == '1) v_q <= ~v_q;
    end
    // an unmarked chain, a marked chain and a pin chain, all two stages in the clk2 domain
    logic u1 = 1'b0, u2 = 1'b0;
    (* altera_attribute = "-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *) logic m1 = 1'b0;
    (* altera_attribute = "-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *) logic m2 = 1'b0;
    logic p1 = 1'b0, p2 = 1'b0;
    always_ff @(posedge MAX10_CLK2_50) begin
        u1 <= t_q;  u2 <= u1;
        m1 <= v_q;  m2 <= m1;
        p1 <= SW[0]; p2 <= p1;
    end
    assign LEDR = {p2, m2, u2};
endmodule
