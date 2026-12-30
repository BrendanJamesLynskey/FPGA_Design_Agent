module pins_top (
  input  logic CLK100MHZ,
  input  logic CPU_RESETN,
  output logic [3:0] LED,
  input  logic  i2s_sd,
  output logic  i2s_bclk,
  output logic  i2s_lrck
);
  logic clk, rst;
  assign clk = CLK100MHZ;
  reset_sync u_rs (.clk(clk), .rst_n_async(CPU_RESETN), .rst(rst));

  logic [10:0] cnt;
  always_ff @(posedge clk) if (rst) cnt <= '0; else cnt <= cnt + 11'd1;
  assign i2s_bclk = cnt[4];
  assign i2s_lrck = cnt[10];
  logic sd_s;
  sync2 u_s (.clk(clk), .rst(rst), .d(i2s_sd), .q(sd_s));
  logic [31:0] sh;
  wire shift = (cnt[4:0] == 5'd6);
  always_ff @(posedge clk) if (shift) sh <= {sh[30:0], sd_s};
  assign LED = sh[31:28];

endmodule
