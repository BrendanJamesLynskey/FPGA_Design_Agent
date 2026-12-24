`default_nettype none
// Doubles each byte.
module scale (
  input  wire       clk,
  input  wire       rst,
  input  wire       s_valid,
  output wire       s_ready,
  input  wire [7:0] s_data,
  output reg        m_valid,
  input  wire       m_ready,
  output reg  [8:0] m_data
);
  assign s_ready = !m_valid || m_ready;

  always_ff @(posedge clk) begin
    if (rst) begin
      m_valid <= 1'b0;
      m_data  <= '0;
    end else if (s_ready) begin
      m_valid <= s_valid;
      if (s_valid) m_data <= {s_data, 1'b0};
    end
  end
endmodule
`default_nettype wire
