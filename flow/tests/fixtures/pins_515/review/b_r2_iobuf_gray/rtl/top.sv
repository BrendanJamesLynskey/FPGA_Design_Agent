module pins_top (
  input  logic CLK100MHZ,
  input  logic CPU_RESETN,
  output logic [3:0] LED,
  inout  wire  i2c_sda,
  inout  wire  i2c_scl,
  output logic  lat_stb
);
  logic clk, rst;
  assign clk = CLK100MHZ;
  reset_sync u_rs (.clk(clk), .rst_n_async(CPU_RESETN), .rst(rst));

  logic [7:0] q;
  wire qt = (q == 8'd124);
  always_ff @(posedge clk) if (rst || qt) q <= '0; else q <= q + 8'd1;
  logic [1:0] ph;
  logic [3:0] n;
  logic [8:0] sh;
  logic scl_r;
  always_ff @(posedge clk)
    if (rst) begin ph <= '0; n <= '0; sh <= 9'h0A1; scl_r <= 1'b1; end
    else if (qt) begin
      ph <= ph + 2'd1;
      scl_r <= (ph == 2'd1) || (ph == 2'd2);
      if (ph == 2'd3) begin
        n <= (n == 4'd8) ? 4'd0 : n + 4'd1;
        sh <= (n == 4'd8) ? 9'h143 : {sh[7:0], 1'b1};
      end
    end
  wire sda_in, scl_in;
  IOBUF u_sda (.IO(i2c_sda), .I(sh[8]), .T(sh[8]), .O(sda_in));
  IOBUF u_scl (.IO(i2c_scl), .I(scl_r), .T(scl_r), .O(scl_in));
  // latch strobe: two-bit Gray state, one bit changes at a time
  logic [1:0] g;
  always_ff @(posedge clk)
    if (rst) g <= 2'b00;
    else if (qt) case (g)
      2'b00: if (n == 4'd8) g <= 2'b01;
      2'b01: g <= 2'b11;
      2'b11: g <= 2'b10;
      default: if (n != 4'd8) g <= 2'b00;
    endcase
  assign lat_stb = g[0] & g[1] | g[0] & ~g[1];
  logic a_s, c_s;
  sync2 u_a (.clk(clk), .rst(rst), .d(sda_in), .q(a_s));
  sync2 u_c (.clk(clk), .rst(rst), .d(scl_in), .q(c_s));
  assign LED = {a_s, c_s, g};

endmodule
