// Debounce one synchronised button: a level must differ from the accepted level
// for DEBOUNCE_CYCLES consecutive clocks to be accepted. rise is high in the clock
// in which the accepted level goes 0 -> 1 (the same clock the level register updates).
module t1_debounce #(
    parameter int DEBOUNCE_CYCLES = 1000000
) (
    input  logic clk,
    input  logic rst,      // synchronous, active high
    input  logic synced,   // button level, already synchronised to clk
    output logic rise      // one-clock pulse on an accepted rising edge
);
    localparam int W = $clog2(DEBOUNCE_CYCLES + 1);
    localparam logic [W-1:0] LIM = W'(DEBOUNCE_CYCLES - 1);

    logic         deb;
    logic [W-1:0] dcnt;

    wire at_limit = (dcnt >= LIM);

    always_ff @(posedge clk) begin
        if (rst) begin
            deb  <= 1'b0;
            dcnt <= '0;
        end else if (synced == deb) begin
            dcnt <= '0;
        end else if (at_limit) begin
            deb  <= synced;
            dcnt <= '0;
        end else begin
            dcnt <= dcnt + 1'b1;
        end
    end

    assign rise = synced && !deb && at_limit;
endmodule
