// f45_bus_in_two_rows_top.sv: brief 471 seeded fault. a counter goes straight into two rows of registers on another clock. The timing analyser lists each bit as a possible synchroniser; nothing marks or holds the value
module f45_bus_in_two_rows_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    output logic [7:0] LEDR
);
    logic [15:0] v = '0;
    always_ff @(posedge MAX10_CLK1_50) v <= v + 16'd1;
    logic [15:0] a = '0, b = '0;                // each a[n] feeds only b[n], so the analyser lists sixteen possible chains
    always_ff @(posedge MAX10_CLK2_50) begin
        a <= v;
        b <= a;
    end
    assign LEDR = b[15:8] ^ b[7:0];
endmodule
