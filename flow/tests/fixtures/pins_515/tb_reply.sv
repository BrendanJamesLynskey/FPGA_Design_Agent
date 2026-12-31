// A device that answers: it sends a fixed pattern, one bit on each launch edge of the design's own clock, TCO ns after it (transport delay). Prints what the design made of it.
`timescale 1ns/1ps
module tb;
  localparam logic [0:23] PAT = 24'b1011_0010_0111_0100_0110_1010;
  logic clk = 0, rst_n = 0, d = 1'b0; wire [3:0] led; wire sel, sck; integer i = 0;
  always #5 clk = ~clk;
  pins_top u_dut (.CLK100MHZ(clk), .CPU_RESETN(rst_n), .LED(led), `PORTS);
  // each transfer starts at the first bit again: the select sends it, or (CLOCK_FIRST) the first launch edge does
  always @(negedge sel) begin
`ifdef CLOCK_FIRST
    i = -1;
`else
    i = 0; d <= #(`TCO) PAT[0];
`endif
  end
  always @(`LAUNCH sck) if (!sel) begin i = i + 1; d <= #(`TCO) PAT[i]; end
  initial begin #203 rst_n = 1; #90000 $display("led %b", led); $finish; end
endmodule
