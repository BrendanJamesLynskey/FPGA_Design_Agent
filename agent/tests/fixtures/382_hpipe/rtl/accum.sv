`default_nettype none
// Sums every four values into one result.
module accum (
  input  wire        clk,
  input  wire        rst,
  input  wire        s_valid,
  output wire        s_ready,
  input  wire [8:0]  s_data,
  output reg         m_valid,
  input  wire        m_ready,
  output reg  [10:0] m_sum
);
  reg [10:0] acc;
  reg [1:0]  n;

  assign s_ready = !m_valid || m_ready;

  always_ff @(posedge clk) begin
    if (rst) begin
      acc     <= '0;
      n       <= '0;
      m_valid <= 1'b0;
      m_sum   <= '0;
    end else begin
      if (m_valid && m_ready) m_valid <= 1'b0;
      if (s_valid && s_ready) begin
        n <= n + 2'd1;
        if (n == 2'd3) begin
          m_valid <= 1'b1;
          m_sum   <= acc + {2'b0, s_data};
          acc     <= '0;
        end else begin
          acc <= acc + {2'b0, s_data};
        end
      end
    end
  end
endmodule
`default_nettype wire
