// f36_address_not_synchronised_top.sv: brief 458 seeded fault. a counter of one clock addresses a memory read by another clock, with no synchroniser.
module f36_address_not_synchronised_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    output logic [7:0] LEDR
);
    logic [8:0] a = '0;
    always_ff @(posedge MAX10_CLK1_50) a <= a + 1'b1;
    logic [8:0] wa = '0;
    logic [7:0] wd = '0, rd = '0;
    logic [7:0] mem [512];
    always_ff @(posedge MAX10_CLK2_50) begin
        wa <= wa + 1'b1;
        wd <= wd + 8'd37;
        mem[wa] <= wd;
        rd <= mem[a];             // a changes at any moment of this clock
    end
    assign LEDR = rd;
endmodule
