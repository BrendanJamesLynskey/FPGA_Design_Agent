// fifo_mem: DEPTH x WIDTH storage.
// Ports: clk (write clock), we (write enable), waddr, wdata: synchronous write.
//        raddr -> rdata: asynchronous (combinational) read, latency 0.
// Read-during-write to the same address returns the old/new data unspecified-by-use:
// the FIFO never reads an address being written while it is an unread entry.
module fifo_mem #(
    parameter int WIDTH = 8,
    parameter int DEPTH = 8,
    parameter int AW    = $clog2(DEPTH)
) (
    input  logic             clk,
    input  logic             we,
    input  logic [AW-1:0]    waddr,
    input  logic [WIDTH-1:0] wdata,
    input  logic [AW-1:0]    raddr,
    output logic [WIDTH-1:0] rdata
);
  logic [WIDTH-1:0] mem[DEPTH];

  always_ff @(posedge clk) begin
    if (we) mem[waddr] <= wdata;
  end

  assign rdata = mem[raddr];
endmodule
