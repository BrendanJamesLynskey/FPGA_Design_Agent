module pins_top (
  input  logic CLK100MHZ,
  input  logic CPU_RESETN,
  output logic [3:0] LED,
  input  logic  gyro_miso,
  output logic  gyro_sck,
  output logic  gyro_ss_n
);
  logic clk, rst;
  assign clk = CLK100MHZ;
  reset_sync u_rs (.clk(clk), .rst_n_async(CPU_RESETN), .rst(rst));

  logic [2:0] div;
  logic [5:0] half;
  always_ff @(posedge clk)
    if (rst) begin div <= '0; half <= '0; gyro_sck <= 1'b0; gyro_ss_n <= 1'b1; end
    else begin
      div <= (div == 3'd5) ? 3'd0 : div + 3'd1;
      if (div == 3'd5) begin
        half <= (half == 6'd19) ? 6'd0 : half + 6'd1;
        gyro_ss_n <= (half == 6'd19);
        if (half >= 6'd1 && half <= 6'd16) gyro_sck <= ~gyro_sck;
      end
    end
  (* ASYNC_REG = "TRUE" *) logic m1, m2;
  always_ff @(posedge clk) begin m1 <= gyro_miso; m2 <= m1; end
  logic sck_q;
  always_ff @(posedge clk) sck_q <= gyro_sck;
  logic [7:0] sh;
  always_ff @(posedge clk) if (gyro_sck & ~sck_q) sh <= {sh[6:0], m2};
  assign LED = sh[7:4];

endmodule
