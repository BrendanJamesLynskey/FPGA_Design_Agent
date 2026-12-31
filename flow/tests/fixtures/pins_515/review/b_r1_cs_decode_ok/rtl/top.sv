module pins_top (
  input  logic CLK100MHZ,
  input  logic CPU_RESETN,
  output logic [3:0] LED,
  output logic [3:0] dev_cs_n,
  output logic  dev_sck,
  output logic  dev_mosi
);
  logic clk, rst;
  assign clk = CLK100MHZ;
  reset_sync u_rs (.clk(clk), .rst_n_async(CPU_RESETN), .rst(rst));

  logic active;
  logic [1:0] chan;
  logic [5:0] t;
  always_ff @(posedge clk)
    if (rst) begin active <= 1'b0; chan <= '0; t <= '0; dev_sck <= 1'b0; end
    else begin
      t <= t + 6'd1;
      if (t == 6'd63) active <= 1'b1;
      else if (t == 6'd40) active <= 1'b0;
      if (t == 6'd50) chan <= chan + 2'd1;
      dev_sck <= active & t[2];
    end
  for (genvar i = 0; i < 4; i++) begin : g_cs
    assign dev_cs_n[i] = !(active && (chan == 2'(i)));
  end
  assign dev_mosi = t[4];
  assign LED = {2'b0, chan};

endmodule
