`default_nettype none
// Four blocks in a line: register, double, sum of four, format.
module hpipe (
  input  wire        clk,
  input  wire        rst,
  input  wire        in_valid,
  output wire        in_ready,
  input  wire [7:0]  in_data,
  output wire        out_valid,
  input  wire        out_ready,
  output wire [15:0] out_data,
  output wire [7:0]  beats
);
  wire        s0_valid, s0_ready, s1_valid, s1_ready, s2_valid, s2_ready, beat;
  wire [7:0]  s0_data;
  wire [8:0]  s1_data;
  wire [10:0] s2_sum;

  skid u_skid (.clk(clk), .rst(rst), .s_valid(in_valid), .s_ready(in_ready), .s_data(in_data),
               .m_valid(s0_valid), .m_ready(s0_ready), .m_data(s0_data), .beat(beat));
  scale u_scale (.clk(clk), .rst(rst), .s_valid(s0_valid), .s_ready(s0_ready), .s_data(s0_data),
                 .m_valid(s1_valid), .m_ready(s1_ready), .m_data(s1_data));
  accum u_acc (.clk(clk), .rst(rst), .s_valid(s1_valid), .s_ready(s1_ready), .s_data(s1_data),
               .m_valid(s2_valid), .m_ready(s2_ready), .m_sum(s2_sum));
  fmt u_fmt (.clk(clk), .rst(rst), .s_valid(s2_valid), .s_ready(s2_ready), .s_sum(s2_sum), .beat(beat),
             .m_valid(out_valid), .m_ready(out_ready), .m_word(out_data), .beats(beats));
endmodule
`default_nettype wire
