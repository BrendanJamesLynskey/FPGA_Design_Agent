// in_spi_clock: a serial link whose clock (JB1) and data (JB2) are sampled by the board clock: both are data.
// FAULT: the edge detector compares the pin itself with its first sample.
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic JB1, input logic JB2, output logic [3:0] LED);
  logic rst;
  reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
  logic sck, mosi, sck_d;
`ifdef FAULT
  assign sck  = JB1;
  sync2 u_d (.clk(CLK100MHZ), .rst(rst), .d(JB2), .q(mosi));
`else
  sync2 #(.WIDTH(2)) u_s (.clk(CLK100MHZ), .rst(rst), .d({JB1, JB2}), .q({sck, mosi}));
`endif
  logic [7:0] sh;
  logic [2:0] n;
  always_ff @(posedge CLK100MHZ) begin
    if (rst) begin sck_d <= 1'b0; sh <= '0; n <= '0; end
    else begin
      sck_d <= sck;
      if (sck && !sck_d) begin sh <= {sh[6:0], mosi}; n <= n + 3'd1; end
    end
  end
  assign LED = {n[2], sh[2:0] ^ sh[5:3]};
endmodule
