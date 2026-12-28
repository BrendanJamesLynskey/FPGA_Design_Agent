// f32_input_delay_right_top.sv: brief 458 harmless twin. the same input with both delays in order.
module f32_input_delay_right_top (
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
