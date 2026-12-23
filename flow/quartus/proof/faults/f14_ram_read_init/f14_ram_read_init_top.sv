// f14_ram_read_init_top.sv: brief 368 seeded fault. an inferred RAM whose read register is initialised to 1.
module f14_ram_read_init_top (
    input  logic       MAX10_CLK1_50,
    input  logic [9:0] SW,
    output logic [7:0] LEDR
);
    logic [7:0] mem [0:255];
    logic [7:0] rd_q = 8'hFF;                       // the read register is meant to start at all ones
    logic [7:0] ra = '0;
    logic [9:0] s1 = '0, s2 = '0;
    initial for (int i = 0; i < 256; i++) mem[i] = 8'(i);
    always_ff @(posedge MAX10_CLK1_50) begin
        s1 <= SW; s2 <= s1;
        ra <= ra + 1'b1;
        if (s2[9]) mem[s2[7:0]] <= s2[7:0];
        rd_q <= mem[ra];
    end
    assign LEDR = rd_q;
endmodule
