`default_nettype none
// Input register: a valid/ready byte stream, one word of storage, and a strobe for each byte accepted.
module skid (
  input  wire       clk,
  input  wire       rst,
  input  wire       s_valid,
  output wire       s_ready,
  input  wire [7:0] s_data,
  output reg        m_valid,
  input  wire       m_ready,
  output reg  [7:0] m_data,
  output reg        beat
);
  assign s_ready = !m_valid || m_ready;

  always_ff @(posedge clk) begin
    if (rst) begin
      m_valid <= 1'b0;
      m_data  <= '0;
      beat    <= 1'b0;
    end else begin
      beat <= s_valid && s_ready;
      if (s_ready) begin
        m_valid <= s_valid;
        if (s_valid) m_data <= s_data;
      end
    end
  end
endmodule
`default_nettype wire
