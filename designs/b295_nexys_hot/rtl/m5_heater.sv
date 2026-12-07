// m5_heater.sv: the on-chip heater of brief 295: NB banks of W flip-flops, each flip-flop inverting its neighbour's output (a ring with an inverter at every
// stage), so that with the bank's clock running every flip-flop changes state on every clock edge (all zeros, then all ones, ...). A bank's clock goes
// through its own BUFGCE: with the bank off its clock stops and it draws no clock power, so the heater costs nothing while it is off. Heat is set by
// the number of banks on. The flip-flops are DONT_TOUCH so that synthesis keeps a circuit whose outputs nothing reads.
//
// en_h is in the clk_h domain (registered there). The inputs of the BUFGCE clock enables are those registers, which change only on clk_h edges.

module m5_heater #(
    parameter int NB = 16,
    parameter int W  = 2048
) (
    input logic          clk_h,
    input logic [NB-1:0] en_h
);
    for (genvar b = 0; b < NB; b++) begin : g_bank
        logic gclk;
        BUFGCE u_bg (.I(clk_h), .CE(en_h[b]), .O(gclk));
        (* DONT_TOUCH = "true" *) logic [W-1:0] q = '0;
        always_ff @(posedge gclk) q <= ~{q[W-2:0], q[W-1]};
    end
endmodule
