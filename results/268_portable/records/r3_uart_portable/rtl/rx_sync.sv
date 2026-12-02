// Level synchroniser for one asynchronous bit into clk (portable, two registers).
// Crosses: a level (the serial line). Reset: synchronous, active high, to idle (1).
// q_early = first stage, q = second stage (one clock later).
module rx_sync (
  input  logic clk,
  input  logic rst,
  input  logic d,
  output logic q_early,
  output logic q
);
  always_ff @(posedge clk) begin
    if (rst) begin
      q_early <= 1'b1;
      q       <= 1'b1;
    end else begin
      q_early <= d;
      q       <= q_early;
    end
  end
endmodule
