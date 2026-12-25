// One debounce channel: clean level, 8-bit change counter, change pulses.
module debounce_ch #(
    parameter int DEBOUNCE_CYCLES = 2000000
) (
    input  logic       clk,
    input  logic       rst,        // synchronous, active high
    input  logic       s2,         // synchronised input level
    input  logic       clr_count,  // clears the change counter
    output logic       clean,
    output logic       rise,       // clean level rose this clock
    output logic       fall,       // clean level fell this clock
    output logic [7:0] count
);
    localparam int CW = (DEBOUNCE_CYCLES > 1) ? $clog2(DEBOUNCE_CYCLES) : 1;
    localparam logic [CW-1:0] LAST = CW'(DEBOUNCE_CYCLES - 1);

    logic [CW-1:0] cnt;
    logic          change;

    assign change = (s2 != clean) && (cnt == LAST);
    assign rise   = change && s2;
    assign fall   = change && !s2;

    always_ff @(posedge clk) begin
        if (rst) begin
            clean <= 1'b0;
            cnt   <= '0;
        end else if (s2 != clean) begin
            if (cnt == LAST) begin
                clean <= s2;
                cnt   <= '0;
            end else begin
                cnt <= cnt + 1'b1;
            end
        end else begin
            cnt <= '0;
        end
    end

    // Same-clock clear write and clean-level change: the increment wins and the
    // count becomes 1 (reading chosen to match model.py; ARCHITECTURE.md's
    // other reading, clear wins, is not used).
    always_ff @(posedge clk) begin
        if (rst) count <= 8'd0;
        else if (change) begin
            if (clr_count) count <= 8'd1;
            else           count <= count + 8'd1;
        end else if (clr_count) count <= 8'd0;
    end
endmodule
