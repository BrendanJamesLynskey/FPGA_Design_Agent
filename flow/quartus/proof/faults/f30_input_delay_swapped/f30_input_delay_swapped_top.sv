// f30_input_delay_swapped_top.sv: brief 458 seeded fault. an input delay whose minimum is larger than its maximum.
module f30_input_delay_swapped_top (
    input  logic       MAX10_CLK1_50,
    input  logic [0:0] GPIO,
    output logic [0:0] LEDR
);
    logic q = 1'b0, q2 = 1'b0;
    always_ff @(posedge MAX10_CLK1_50) begin
        q  <= GPIO[0];
        q2 <= q;
    end
    assign LEDR = q2;
endmodule
