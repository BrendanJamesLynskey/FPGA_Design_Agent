// Self-checking counter pair in the muxed clock domain (reset model: reprogram, so initial values, no reset).
// A binary counter and an independently coded Gray twin (incremented by the Gray rule, not by converting
// the binary value) count on every mux_clk edge. Each edge checks twin == binary-to-Gray(binary) and
// binary == previous + 1. Any mismatch adds 1 to err_cnt, which saturates at 0xFFFFFFFF.
module p6_mux_checker (
    input  logic        mux_clk,
    output logic [31:0] bin_cnt,
    output logic [31:0] err_cnt
);
    logic [31:0] gray_twin = 32'h0;
    logic [31:0] prev_cnt  = 32'h0;
    logic        prev_ok   = 1'b0;
    logic        err_ev    = 1'b0;
    logic [31:0] low_bit;
    logic [31:0] flip_mask;
    logic [31:0] gray_next;
    logic        mismatch;

    initial bin_cnt = 32'h0;
    initial err_cnt = 32'h0;

    // Gray increment: even parity flips bit 0; odd parity flips the bit left of the lowest set bit
    // (the top bit itself when the lowest set bit is the top bit, which wraps to 0).
    always_comb begin
        low_bit   = gray_twin & (~gray_twin + 32'd1);
        flip_mask = low_bit[31] ? low_bit : (low_bit << 1);
        gray_next = (^gray_twin) ? (gray_twin ^ flip_mask) : (gray_twin ^ 32'd1);
    end

    assign mismatch = (gray_twin != (bin_cnt ^ (bin_cnt >> 1)))
                    || (prev_ok && (bin_cnt != (prev_cnt + 32'd1)));

    always_ff @(posedge mux_clk) begin
        bin_cnt   <= bin_cnt + 32'd1;
        gray_twin <= gray_next;
        prev_cnt  <= bin_cnt;
        prev_ok   <= 1'b1;
        err_ev    <= mismatch;
        if (err_ev && (err_cnt != 32'hFFFFFFFF)) err_cnt <= err_cnt + 32'd1;
    end
endmodule
