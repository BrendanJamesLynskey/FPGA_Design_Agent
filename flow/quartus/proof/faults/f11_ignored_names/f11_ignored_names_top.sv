// f11_ignored_names_top.sv: brief 368 seeded fault. a false path and a skew bound on a misspelt register.
module f11_ignored_names_top (
    input  logic       MAX10_CLK1_50,
    output logic [3:0] LEDR
);
    logic [25:0] cnt_q = '0;
    always_ff @(posedge MAX10_CLK1_50) cnt_q <= cnt_q + 1'b1;
    assign LEDR = cnt_q[25:22];
endmodule
