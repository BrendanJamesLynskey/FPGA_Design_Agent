// A converter read with no synchroniser: the pin is timed (an input delay on the board clock), and nobody says that it answers a clock this FPGA sends. The converter
// sends each bit on the falling edge, at most 12 ns after it. FAULT: 50 MHz, so the bit is taken 10 ns after the edge that sends it. Twin: 10 MHz.
module pins_top (input logic CLK100MHZ, input logic CPU_RESETN, output logic [3:0] LED, output logic conv, output logic bit_clk, input logic bit_in);
`ifdef FAULT
  localparam int HALF = 1;
`else
  localparam int HALF = 5;
`endif
  logic rst; logic [3:0] div; logic [5:0] slot; logic [13:0] sh;
  reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
  always_ff @(posedge CLK100MHZ)
    if (rst) begin div <= '0; slot <= '0; sh <= '0; conv <= 1'b1; bit_clk <= 1'b1; LED <= '0; end
    else if (div != 4'(HALF - 1)) div <= div + 4'd1;
    else begin
      div  <= '0;
      slot <= slot + 6'd1;
      conv <= slot >= 6'd30;
      if (slot < 6'd30) begin
        bit_clk <= ~bit_clk;
        if (!bit_clk) sh <= {sh[12:0], bit_in};
      end else begin
        bit_clk <= 1'b1;
        if (slot == 6'd40) LED <= sh[13:10];
      end
    end
endmodule
