module pins_top (
  input  logic CLK100MHZ,
  input  logic CPU_RESETN,
  output logic [3:0] LED,
  inout  wire  codec_sda,
  output logic  codec_scl
);
  logic clk, rst;
  assign clk = CLK100MHZ;
  reset_sync u_rs (.clk(clk), .rst_n_async(CPU_RESETN), .rst(rst));

  logic [7:0] q;
  logic [1:0] ph;
  logic [3:0] n;
  logic [7:0] sh;
  wire qt = (q == 8'd249);
  always_ff @(posedge clk)
    if (rst) begin q <= '0; ph <= '0; n <= '0; sh <= 8'h34; codec_scl <= 1'b1; end
    else begin
      q <= qt ? 8'd0 : q + 8'd1;
      if (qt) begin
        ph <= ph + 2'd1;
        codec_scl <= (ph == 2'd1) || (ph == 2'd2);
        if (ph == 2'd3) begin
          n <= (n == 4'd8) ? 4'd0 : n + 4'd1;
          sh <= (n == 4'd8) ? 8'h34 : {sh[6:0], 1'b0};
        end
      end
    end
  wire ack_slot = (n == 4'd8);
  assign codec_sda = ack_slot ? 1'bz : sh[7];
  logic sda_s;
  sync2 u_s (.clk(clk), .rst(rst), .d(codec_sda), .q(sda_s));
  assign LED = {sda_s, n[2:0]};

endmodule
