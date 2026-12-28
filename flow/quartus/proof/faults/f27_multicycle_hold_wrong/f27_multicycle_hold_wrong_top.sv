// f27_multicycle_hold_wrong_top.sv: brief 458 seeded fault. a two-cycle path whose hold multicycle is two, so the hold check moves a whole period too early.
module f27_multicycle_hold_wrong_top (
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
