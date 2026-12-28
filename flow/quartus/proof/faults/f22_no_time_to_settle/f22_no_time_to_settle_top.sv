// f22_no_time_to_settle_top.sv: brief 458 seeded fault. a marked synchroniser whose second stage sits behind a long carry chain, so almost none of the period is left to settle.
module f22_no_time_to_settle_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    output logic [0:0] LEDR
);
    logic [22:0] c = '0;
    logic t_q = 1'b0;
    always_ff @(posedge MAX10_CLK1_50) begin
        c <= c + 1'b1;
        if (c[3:0] == '1) t_q <= ~t_q;
    end
    logic [23:0] k = '0;
    always_ff @(posedge MAX10_CLK2_50) k <= {k[22:0], ~(k[23] ^ k[22] ^ k[21] ^ k[16])};
    (* altera_attribute = "-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *) logic s1 = 1'b0;
    (* altera_attribute = "-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *) logic s2 = 1'b0;
    localparam int DEPTH = 150;
    logic [DEPTH:0] sum;
    logic [DEPTH-1:0] a = '0;
    always_ff @(posedge MAX10_CLK2_50) a <= {a[DEPTH-2:0], k[5]};
    assign sum = {1'b0, a} + {{DEPTH{1'b0}}, s1};      // s1 enters at the bottom of the carry chain and leaves at the top
    always_ff @(posedge MAX10_CLK2_50) begin
        s1 <= t_q;
        s2 <= sum[DEPTH];
    end
    assign LEDR = s2;
endmodule
