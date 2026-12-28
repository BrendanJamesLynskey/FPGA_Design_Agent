// f29_exception_without_path_top.sv: brief 458 seeded fault. a false path between registers that have no path between them.
module f29_exception_without_path_top (
    input  logic       MAX10_CLK1_50,
    output logic [0:0] LEDR
);
    logic [1:0] ph = '0;
    logic [15:0] a = '0, b = '0;
    logic en;
    assign en = ph[0];
    always_ff @(posedge MAX10_CLK1_50) begin
        ph <= ph + 1'b1;
        if (en) a <= a + 16'd3;
        if (en) b <= b ^ (a * 16'd5);          // a changes every second clock and b samples it on the same enable
    end
    assign LEDR = ^b;
endmodule
