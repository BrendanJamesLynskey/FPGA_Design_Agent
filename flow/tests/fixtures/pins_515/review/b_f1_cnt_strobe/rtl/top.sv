module pins_top (
  input  logic CLK100MHZ,
  input  logic CPU_RESETN,
  output logic [3:0] LED,
  output logic  dac_wr_n,
  output logic [7:0] dac_d
);
  logic clk, rst;
  assign clk = CLK100MHZ;
  reset_sync u_rs (.clk(clk), .rst_n_async(CPU_RESETN), .rst(rst));

  logic [7:0] sample;
  seq u_seq (.clk(clk), .rst(rst), .wr_n(dac_wr_n), .sample(sample));
  assign dac_d = sample;
  assign LED = sample[7:4];

endmodule

module seq (input logic clk, input logic rst, output logic wr_n, output logic [7:0] sample);
  logic [4:0] t;
  always_ff @(posedge clk)
    if (rst) begin t <= '0; sample <= '0; end
    else begin
      t <= t + 5'd1;
      if (t == 5'd31) sample <= sample + 8'd3;
    end
  assign wr_n = !(t == 5'd8);
endmodule
