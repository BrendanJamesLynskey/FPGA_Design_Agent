// gray_sync: two-register synchroniser for a gray-coded pointer (one bit changes per step).
// Crosses: gray-coded pointer, from any clock into clk. Latency: 2 clk cycles.
// No reset: pure data pipeline; flushed within 2 cycles of clk.
module gray_sync #(
    parameter int W = 4
) (
    input  logic         clk,
    input  logic [W-1:0] d_in,
    output logic [W-1:0] q_out
);
  logic [W-1:0] s1;

  always_ff @(posedge clk) begin
    s1    <= d_in;
    q_out <= s1;
  end
endmodule
