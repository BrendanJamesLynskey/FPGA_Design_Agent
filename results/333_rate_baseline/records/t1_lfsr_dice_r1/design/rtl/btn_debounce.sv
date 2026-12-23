// btn_debounce: stability filter on an already synchronised level, plus a registered rising-edge pulse.
// The output changes only after the input differed from it for DEBOUNCE_CYCLES clocks
// (a level held exactly DEBOUNCE_CYCLES clocks counts).
module btn_debounce #(
    parameter int DEBOUNCE_CYCLES = 1000000
) (
    input  logic clk,
    input  logic rst,
    input  logic level_in,   // synchronous to clk
    output logic press       // one clock, the clock after the debounced rising edge
);
    localparam int CW = $clog2(DEBOUNCE_CYCLES + 1) + 1;

    logic          deb, prev_deb;
    logic [CW-1:0] cnt;
    logic [CW-1:0] cnt_nxt;

    assign cnt_nxt = cnt + 1'b1;

    always_ff @(posedge clk) begin
        if (rst) begin
            deb      <= 1'b0;
            prev_deb <= 1'b0;
            cnt      <= '0;
            press    <= 1'b0;
        end else begin
            press    <= deb & ~prev_deb;
            prev_deb <= deb;
            if (level_in != deb) begin
                if (int'(cnt_nxt) >= DEBOUNCE_CYCLES) begin
                    deb <= level_in;
                    cnt <= '0;
                end else begin
                    cnt <= cnt_nxt;
                end
            end else begin
                cnt <= '0;
            end
        end
    end
endmodule
