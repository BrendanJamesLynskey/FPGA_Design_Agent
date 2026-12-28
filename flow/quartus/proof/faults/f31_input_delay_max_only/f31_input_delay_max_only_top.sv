// f31_input_delay_max_only_top.sv: brief 458 seeded fault. an input delay with no minimum.
module f31_input_delay_max_only_top (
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
