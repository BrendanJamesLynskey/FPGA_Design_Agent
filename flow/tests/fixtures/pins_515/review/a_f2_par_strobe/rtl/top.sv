module pins_top (
  input  logic CLK100MHZ,
  input  logic CPU_RESETN,
  output logic [3:0] LED,
  input  logic [7:0] adc_d,
  output logic  adc_rd_n
);
  logic clk, rst;
  assign clk = CLK100MHZ;
  reset_sync u_rs (.clk(clk), .rst_n_async(CPU_RESETN), .rst(rst));

  logic take;
  rd_timer u_t (.clk(clk), .rst(rst), .rd_n(adc_rd_n), .take(take));
  logic [7:0] q;
  for (genvar i = 0; i < 8; i++) begin : g_cap
    always_ff @(posedge clk) if (take) q[i] <= adc_d[i];
  end
  assign LED = q[7:4] ^ q[3:0];

endmodule

module rd_timer (input logic clk, input logic rst, output logic rd_n, output logic take);
  logic [3:0] c;
  always_ff @(posedge clk)
    if (rst) begin c <= '0; rd_n <= 1'b1; end
    else begin
      c <= (c == 4'd11) ? 4'd0 : c + 4'd1;
      if (c == 4'd0) rd_n <= 1'b0;
      else if (c == 4'd6) rd_n <= 1'b1;
    end
  assign take = (c == 4'd4);
endmodule
