// rst_fifo: a small asynchronous FIFO with Gray pointers, CLK_B to the board clock. FAULT: a flush resets the write side alone, so the pointers disagree.
module edge_top (input logic CLK100MHZ, input logic CPU_RESETN, input logic CLK_B, input logic JB1, input logic JB2, input logic JB4, output logic [3:0] LED);
  logic rst_a, rst_b, flush;
  reset_sync u_ra (.clk(CLK100MHZ), .rst_n_async(CPU_RESETN), .rst(rst_a));
  reset_sync u_rb (.clk(CLK_B), .rst_n_async(CPU_RESETN), .rst(rst_b));
  sync2 u_f (.clk(CLK_B), .rst(rst_b), .d(JB4), .q(flush));
  logic [3:0] mem [0:7];
  logic [3:0] wb, wg, rb, rg;
  (* ASYNC_REG = "TRUE" *) logic [3:0] wg1, wg2, rg1, rg2;
  wire [3:0] wbn = wb + 4'd1, rbn = rb + 4'd1;
  logic full, wrst;
`ifdef FAULT
  assign wrst = rst_b | flush;
`else
  assign wrst = rst_b;
`endif
  always_ff @(posedge CLK_B) begin rg1 <= rg; rg2 <= rg1; end
  assign full = wg == {~rg2[3:2], rg2[1:0]};
  always_ff @(posedge CLK_B)
    if (wrst) begin wb <= '0; wg <= '0; end
    else if (JB1 && !full && !flush) begin wb <= wbn; wg <= wbn ^ (wbn >> 1); end
  always_ff @(posedge CLK_B) if (JB1 && !full) mem[wb[2:0]] <= wb ^ {4{JB2}};
  always_ff @(posedge CLK100MHZ) begin wg1 <= wg; wg2 <= wg1; end
  logic [3:0] q;
  always_ff @(posedge CLK100MHZ)
    if (rst_a) begin rb <= '0; rg <= '0; q <= '0; end
    else if (rg != wg2) begin rb <= rbn; rg <= rbn ^ (rbn >> 1); q <= mem[rb[2:0]]; end
  assign LED = q;
endmodule
