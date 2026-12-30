module pins_top (
  input  logic CLK100MHZ,
  input  logic CPU_RESETN,
  output logic [3:0] LED,
  input  logic  adc_sdata,
  output logic  adc_sclk,
  output logic  adc_cs_n
);
  logic clk, rst;
  assign clk = CLK100MHZ;
  reset_sync u_rs (.clk(clk), .rst_n_async(CPU_RESETN), .rst(rst));

  logic [2:0] ph;
  logic [4:0] bitn;
  always_ff @(posedge clk)
    if (rst) begin ph <= '0; bitn <= '0; adc_sclk <= 1'b0; adc_cs_n <= 1'b1; end
    else begin
      ph <= (ph == 3'd5) ? 3'd0 : ph + 3'd1;
      if (ph == 3'd5) begin
        bitn <= (bitn == 5'd19) ? 5'd0 : bitn + 5'd1;
        adc_cs_n <= !(bitn == 5'd19 || bitn < 5'd15);
      end
      adc_sclk <= !adc_cs_n && (ph >= 3'd2 && ph <= 3'd4);
    end
  // rising edge of adc_sclk at ph 2->3; take it three clocks later, after the synchroniser
  logic sd_s;
  sync2 u_s (.clk(clk), .rst(rst), .d(adc_sdata), .q(sd_s));
  logic [3:0] dly;
  always_ff @(posedge clk) dly <= {dly[2:0], (!adc_cs_n && ph == 3'd2)};
  logic [15:0] sh;
  always_ff @(posedge clk) if (dly[3]) sh <= {sh[14:0], sd_s};
  assign LED = sh[15:12];

endmodule
