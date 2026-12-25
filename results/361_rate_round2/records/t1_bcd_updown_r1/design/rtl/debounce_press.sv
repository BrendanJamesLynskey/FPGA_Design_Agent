// debounce_press: level must differ from the debounced level for DEBOUNCE_CYCLES
// consecutive clocks before the debounced level follows; a press event (one clock)
// is produced on a 0->1 change only, none on release or while held.
module debounce_press #(
    parameter int DEBOUNCE_CYCLES = 1000000
) (
    input  logic clk,
    input  logic rst,     // synchronous, active high
    input  logic d,       // already synchronised
    output logic press    // one-clock pulse, registered
);
    localparam int CW = (DEBOUNCE_CYCLES > 1) ? $clog2(DEBOUNCE_CYCLES + 1) : 1;
    localparam logic [CW-1:0] LAST = CW'(DEBOUNCE_CYCLES - 1);

    logic          deb;
    logic [CW-1:0] cnt;

    always_ff @(posedge clk) begin
        if (rst) begin
            deb   <= 1'b0;
            cnt   <= '0;
            press <= 1'b0;
        end else begin
            press <= 1'b0;
            if (d == deb) begin
                cnt <= '0;
            end else if (cnt >= LAST) begin
                deb   <= d;
                cnt   <= '0;
                press <= d;
            end else begin
                cnt <= cnt + CW'(1);
            end
        end
    end
endmodule
