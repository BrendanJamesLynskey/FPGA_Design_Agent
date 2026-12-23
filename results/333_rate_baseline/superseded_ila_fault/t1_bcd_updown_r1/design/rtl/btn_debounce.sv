// Debounce a synchronised button level and give a one-clock pulse on each accepted 0 -> 1 change.
module btn_debounce #(
    parameter int DEBOUNCE_CYCLES = 1000000
) (
    input  logic clk,
    input  logic rst,      // synchronous, active high
    input  logic din,      // already synchronised to clk
    output logic press     // one-clock pulse when the debounced level rises
);
    localparam int CW = (DEBOUNCE_CYCLES > 1) ? $clog2(DEBOUNCE_CYCLES) : 1;
    logic [CW-1:0] cnt;
    logic          level;  // debounced level

    always_ff @(posedge clk) begin
        press <= 1'b0;
        if (rst) begin
            cnt   <= '0;
            level <= 1'b0;
            press <= 1'b0;
        end else if (din == level) begin
            cnt <= '0;
        end else if (cnt == CW'(DEBOUNCE_CYCLES - 1)) begin
            cnt   <= '0;
            level <= din;
            press <= din;   // din differs from level, so din=1 is a rising change
        end else begin
            cnt <= cnt + 1'b1;
        end
    end
endmodule
