// f15_da_self_clear_top.sv: brief 368 seeded fault. A register's output is its own asynchronous clear (Design Assistant A102).
module f15_da_self_clear_top (
    input  logic       MAX10_CLK1_50,
    output logic [1:0] LEDR
);
    logic [3:0] c = '0;
    logic p_q = 1'b0;
    always_ff @(posedge MAX10_CLK1_50) c <= c + 1'b1;
    always_ff @(posedge MAX10_CLK1_50 or posedge p_q) begin
        if (p_q) p_q <= 1'b0;                       // the register clears itself
        else     p_q <= c[3];
    end
    assign LEDR = {c[3], p_q};
endmodule
