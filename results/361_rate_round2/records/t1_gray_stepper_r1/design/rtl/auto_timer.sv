// auto_timer.sv: one tick every RATE * TICK_CYCLES clocks while en is high.
module auto_timer #(
    parameter int TICK_CYCLES = 100000,
    parameter int RATE_RESET  = 250
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        en,        // AUTO and RATE != 0
    input  logic [15:0] rate,
    output logic        tick
);
    localparam int W = 40;
    logic [W-1:0] acnt, nxt;
    // Architecture predicts 0 DSP: build the constant multiply in fabric.
    (* use_dsp = "no" *) logic [W-1:0] limit_r;

    assign nxt  = acnt + W'(1);
    assign tick = en && (nxt >= limit_r);

    always_ff @(posedge clk) begin
        if (rst) begin
            acnt    <= '0;
            limit_r <= W'(RATE_RESET) * W'(TICK_CYCLES);
        end else begin
            limit_r <= W'(rate) * W'(TICK_CYCLES);   // one clock behind RATE
            if (tick || !en) acnt <= '0;
            else             acnt <= nxt;
        end
    end
endmodule
