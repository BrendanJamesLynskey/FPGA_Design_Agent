// pseq_debounce: stable-for-N-clocks filter on an already synchronised level.
// press is a combinational one-clock pulse in the clock where a debounced rising edge is accepted.
module pseq_debounce #(
    parameter int DEBOUNCE_CYCLES = 1000000
) (
    input  logic clk,
    input  logic rst,      // synchronous, active high
    input  logic din,      // synchronised button level
    output logic press     // accepted debounced press (rising edge)
);
    localparam int CW = $clog2(DEBOUNCE_CYCLES + 1) + 1;

    logic          stable;
    logic [CW-1:0] cnt;
    logic [CW-1:0] cnt_inc;
    logic          accept;

    assign cnt_inc = cnt + 1'b1;
    assign accept  = (din != stable) && (cnt_inc >= CW'(DEBOUNCE_CYCLES));
    assign press   = accept && din;

    always_ff @(posedge clk) begin
        if (rst) begin
            stable <= 1'b0;
            cnt    <= '0;
        end else if (din != stable) begin
            if (accept) begin
                stable <= din;
                cnt    <= '0;
            end else begin
                cnt <= cnt_inc;
            end
        end else begin
            cnt <= '0;
        end
    end
endmodule
