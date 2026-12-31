// A converter in SPI mode 1: it sends each bit on the rising edge (at most 30 ns after it) and the bit is to be taken on the falling one. The clock is 2.5 MHz.
// FAULT: the bit is taken on the rising edge, so the first one is taken before the converter has sent any and every word is one bit out. Twin: on the falling edge.
module spi_m1 (input logic clk, rst, go, so, output logic sck, ss_n, valid, output logic [15:0] word);
  logic [4:0] div; logic [5:0] half; logic run; logic [15:0] sh;
  wire tick = div == 5'd19;
  always_ff @(posedge clk)
    if (rst) begin div <= '0; half <= '0; run <= 1'b0; sck <= 1'b0; ss_n <= 1'b1; valid <= 1'b0; sh <= '0; word <= '0; end
    else begin
      valid <= 1'b0;
      if (!run) begin div <= '0; half <= '0; if (go) begin run <= 1'b1; ss_n <= 1'b0; end end
      else begin
        div <= tick ? '0 : div + 5'd1;
        if (tick) begin
          half <= half + 6'd1;
          if (half < 6'd32) begin
            sck <= ~half[0];
`ifdef FAULT
            if (!half[0]) sh <= {sh[14:0], so};
`else
            if (half[0]) sh <= {sh[14:0], so};
`endif
          end else begin run <= 1'b0; ss_n <= 1'b1; word <= sh; valid <= 1'b1; end
        end
      end
    end
endmodule

module pins_top (input logic CLK100MHZ, input logic CPU_RESETN, output logic [3:0] LED, output logic ss_n, output logic sck, input logic so);
  logic rst, so_s, valid; logic [15:0] word; logic [15:0] every;
  reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
  sync2 u_so (.clk(CLK100MHZ), .rst(rst), .d(so), .q(so_s));
  always_ff @(posedge CLK100MHZ) every <= rst ? '0 : every + 16'd1;
  spi_m1 u_spi (.clk(CLK100MHZ), .rst(rst), .go(every == 16'd9), .so(so_s), .sck(sck), .ss_n(ss_n), .valid(valid), .word(word));
  always_ff @(posedge CLK100MHZ) if (rst) LED <= '0; else if (valid) LED <= word[15:12];
endmodule
