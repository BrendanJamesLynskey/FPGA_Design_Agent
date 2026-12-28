// f42_crosses_twice_top.sv: brief 460 seeded fault. one register crosses into a right synchroniser and also clears a register of the other clock directly.
module f42_crosses_twice_top (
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
    logic t_s, x = 1'b0;
    sync2 #(.WIDTH(1)) u_t (.clk(MAX10_CLK2_50), .rst(1'b0), .d(t_q), .q(t_s));
    always_ff @(posedge MAX10_CLK2_50 or posedge t_q)
        if (t_q) x <= 1'b0;
        else     x <= ~x;
    assign LEDR = {x, t_s};
endmodule
