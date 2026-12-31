// One line shared by several boards, pulled up: any of them pulls it low to say "busy". Written with the I/O buffer itself. FAULT: the buffer always drives, so it holds
// the line high against another board. Twin: the data is a constant low and the value is on the tri-state pin.
module pins_top (input logic CLK100MHZ, input logic CPU_RESETN, output logic [3:0] LED, inout wire busy_line);
  logic rst, free, seen, seen_s; logic [23:0] n;
  reset_sync u_rst (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst));
  sync2 u_s (.clk(CLK100MHZ), .rst(rst), .d(seen), .q(seen_s));
`ifdef FAULT
  IOBUF u_io (.IO(busy_line), .I(free), .O(seen), .T(1'b0));
`else
  IOBUF u_io (.IO(busy_line), .I(1'b0), .O(seen), .T(free));
`endif
  always_ff @(posedge CLK100MHZ)
    if (rst) begin n <= '0; free <= 1'b1; LED <= '0; end
    else begin n <= n + 24'd1; free <= n[23:20] != 4'd3; LED <= {3'b000, seen_s}; end
endmodule
