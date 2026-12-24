// f9_sync_second_load_top.sv: brief 368 seeded fault. a second load on the first stage of a crossing synchroniser.
module f9_sync_second_load_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    output logic [1:0] LEDR
);
    logic [22:0] c = '0;
    always_ff @(posedge MAX10_CLK1_50) c <= c + 1'b1;
    logic s1 = 1'b0, s2 = 1'b0, peek = 1'b0;
    always_ff @(posedge MAX10_CLK2_50) begin
        s1   <= c[22];
        s2   <= s1;
        peek <= s1 ^ s2;          // a second load on the first stage
    end
    assign LEDR = {peek, s2};
endmodule
