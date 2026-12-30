// Three events, a rest, then a reset or a clear of the kind the fixture has, and a rest again: does the receiver see an event that nobody sent?
`timescale 1ns/1ps
module tb;
  logic clk = 0, clk_b = 0, rst_n = 0, jb1 = 0, jb2 = 0, jb4 = 0;
  logic [3:0] led, before_led, after_led;
  int moves = 0;
  logic watch = 0;
  always #5.0 clk = ~clk;
  always #6.85 clk_b = ~clk_b;
  edge_top dut (.CLK100MHZ(clk), .CPU_RESETN(rst_n), .CLK_B(clk_b), .LED(led)
`ifdef HAS_JB1
    , .JB1(jb1)
`endif
`ifdef HAS_JB2
    , .JB2(jb2)
`endif
`ifdef HAS_JB4
    , .JB4(jb4)
`endif
  );
  always @(led) if (watch) begin moves++; $display("led %0d", led); end
  initial begin
    #203 rst_n = 1;
    #400;
    repeat (3) begin @(negedge clk_b) jb1 = 1; @(negedge clk_b); @(negedge clk_b) jb1 = 0; repeat (20) @(negedge clk_b); end
    #1000 before_led = led;
`ifdef HAS_JB4
    watch = 1; jb4 = 1;
`ifdef EVENT_IN_CLEAR
    @(negedge clk_b) jb1 = 1; @(negedge clk_b); @(negedge clk_b) jb1 = 0;
`endif
    #200 jb4 = 0;
`else
    rst_n = 0; #150 watch = 1; #50 rst_n = 1;
`endif
    #1000 after_led = led;
    $display("before %0d after %0d moves %0d", before_led, after_led, moves);
    $finish;
  end
endmodule
