`default_nettype none
// Numbers each result and counts the input bytes seen.
module fmt (
  input  wire        clk,
  input  wire        rst,
  input  wire        s_valid,
  output wire        s_ready,
  input  wire [10:0] s_sum,
  input  wire        beat,
  output reg         m_valid,
  input  wire        m_ready,
  output reg  [15:0] m_word,
  output reg  [7:0]  beats
);
  reg [4:0] seq;

  assign s_ready = !m_valid || m_ready;

  always_ff @(posedge clk) begin
    if (rst) begin
      seq     <= '0;
      m_valid <= 1'b0;
      m_word  <= '0;
      beats   <= '0;
    end else begin
      if (beat) beats <= beats + 8'd1;
      if (s_ready) begin
        m_valid <= s_valid;
        if (s_valid) begin
          m_word <= {seq, s_sum};
          seq    <= seq + 5'd1;
        end
      end
    end
  end
endmodule
`default_nettype wire
