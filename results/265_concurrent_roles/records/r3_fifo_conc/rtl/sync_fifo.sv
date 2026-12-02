// Synchronous FWFT FIFO with registered almost_full.
module sync_fifo #(
    parameter int WIDTH    = 8,
    parameter int DEPTH    = 8,
    parameter int AF_LEVEL = 6
) (
    input  logic                     clk,
    input  logic                     rst,
    input  logic                     wr_en,
    input  logic [WIDTH-1:0]         wr_data,
    input  logic                     rd_en,
    output logic [WIDTH-1:0]         rd_data,
    output logic                     full,
    output logic                     empty,
    output logic                     almost_full,
    output logic [$clog2(DEPTH):0]   count
);
  localparam int AW = $clog2(DEPTH);

  logic [WIDTH-1:0] mem [DEPTH];
  logic [AW-1:0]    wr_ptr, rd_ptr;

  // Accept decisions use pre-edge status. Write-when-full and read-when-empty
  // are ignored; with empty, a simultaneous read is ignored (write wins).
  logic do_wr, do_rd;
  assign do_wr = wr_en & ~full;
  assign do_rd = rd_en & ~empty;

  logic [AW:0] count_nxt;
  always_comb begin
    count_nxt = count;
    if (do_wr && !do_rd) count_nxt = count + 1'b1;
    else if (!do_wr && do_rd) count_nxt = count - 1'b1;
  end

  always_ff @(posedge clk) begin
    if (do_wr) mem[wr_ptr] <= wr_data;  // reset wins: pointers reset, entry unreachable
  end

  always_ff @(posedge clk) begin
    if (rst) begin
      wr_ptr      <= '0;
      rd_ptr      <= '0;
      count       <= '0;
      full        <= 1'b0;
      empty       <= 1'b1;
      almost_full <= 1'b0;
    end else begin
      if (do_wr) wr_ptr <= wr_ptr + 1'b1;  // DEPTH power of two: natural wrap
      if (do_rd) rd_ptr <= rd_ptr + 1'b1;
      count       <= count_nxt;
      full        <= (count_nxt == (AW+1)'(DEPTH));
      empty       <= (count_nxt == '0);
      almost_full <= (count_nxt >= (AW+1)'(AF_LEVEL));
    end
  end

  assign rd_data = mem[rd_ptr];
endmodule
