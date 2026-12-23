// Debounce of an already synchronised level: the level is accepted after it differs from the
// accepted value for DEBOUNCE_CYCLES consecutive clocks. pulse = rising edge of the accepted level.
module bcd_debounce #(
    parameter int DEBOUNCE_CYCLES = 1000000
) (
    input  logic clk,
    input  logic rst,    // synchronous, active high
    input  logic din,    // synchronised input
    output logic pulse   // one clock per accepted rising edge
);
    localparam int CW = $clog2(DEBOUNCE_CYCLES + 1);

    logic [CW-1:0] cnt;
    logic [CW-1:0] cnt_n;
    logic          deb;
    logic          prev;

    assign cnt_n = cnt + CW'(1);
    assign pulse = deb & ~prev;

    always_ff @(posedge clk) begin
        if (rst) begin
            cnt  <= '0;
            deb  <= 1'b0;
            prev <= 1'b0;
        end else begin
            prev <= deb;
            if (din == deb) begin
                cnt <= '0;
            end else if (int'(cnt_n) >= DEBOUNCE_CYCLES) begin
                deb <= din;
                cnt <= '0;
            end else begin
                cnt <= cnt_n;
            end
        end
    end
endmodule
