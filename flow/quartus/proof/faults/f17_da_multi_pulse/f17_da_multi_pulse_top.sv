// f17_da_multi_pulse_top.sv: brief 368 seeded fault. a structure that generates multiple pulses (Design Assistant A106).
module f17_da_multi_pulse_top (
    input  logic       MAX10_CLK1_50,
    output logic [1:0] LEDR
);
    logic [3:0] c = '0;
    logic seen = 1'b0;
    always_ff @(posedge MAX10_CLK1_50) c <= c + 1'b1;
    (* keep *) wire fb;
    (* keep *) wire osc = c[3] & ~fb;               // a gate fed back through an inverter: pulses as long as c[3] is high
    assign fb = osc;
    always_ff @(posedge MAX10_CLK1_50) seen <= osc;
    assign LEDR = {c[3], seen};
endmodule
