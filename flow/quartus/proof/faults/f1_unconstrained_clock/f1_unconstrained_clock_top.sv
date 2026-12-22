// f1_unconstrained_clock_top.sv: brief 351 seeded fault 1. Two board clocks drive two counters; the SDC constrains only
// MAX10_CLK1_50. Expected: the timing analyser finds MAX10_CLK2_50 acting as a clock with no clock assignment, and the gates
// post_route_clocks_defined and no_unconstrained_endpoints fail. Each counter's top bits go to LEDs.
module f1_unconstrained_clock_top (
    input  logic       MAX10_CLK1_50,
    input  logic       MAX10_CLK2_50,
    input  logic [1:0] KEY,
    output logic [9:0] LEDR
);
    logic [1:0]  r1 = '0, r2 = '0;       // reset synchronisers, one per clock (KEY[0] is active low)
    logic [24:0] c1 = '0, c2 = '0;
    always_ff @(posedge MAX10_CLK1_50) begin
        r1 <= {r1[0], ~KEY[0]};
        c1 <= r1[1] ? '0 : c1 + 1'b1;
    end
    always_ff @(posedge MAX10_CLK2_50) begin
        r2 <= {r2[0], ~KEY[0]};
        c2 <= r2[1] ? '0 : c2 + 1'b1;
    end
    assign LEDR = {c2[24:20], c1[24:20]};
endmodule
