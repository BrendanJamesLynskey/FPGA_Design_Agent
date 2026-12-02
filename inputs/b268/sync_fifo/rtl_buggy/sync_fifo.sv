// Synchronous first-word-fall-through FIFO with an almost-full flag. See spec.md for the behaviour.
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
    logic [WIDTH-1:0]         mem [DEPTH];
    logic [$clog2(DEPTH)-1:0] wptr, rptr;
    logic [$clog2(DEPTH):0]   next_count;
    logic                     do_wr, do_rd;

    assign full    = (count == DEPTH);
    assign empty   = (count == 0);
    assign do_wr   = wr_en && (!full || rd_en);
    assign do_rd   = rd_en && (!empty || wr_en);
    assign rd_data = mem[rptr];
    assign next_count = count + ($bits(count))'(do_wr) - ($bits(count))'(do_rd);

    always_ff @(posedge clk) begin
        if (rst) begin
            wptr        <= '0;
            rptr        <= '0;
            count       <= '0;
            almost_full <= 1'b1;
        end else begin
            if (do_wr) begin
                mem[wptr] <= wr_data;
                wptr      <= wptr + 1'b1;
            end
            if (do_rd) rptr <= rptr + 1'b1;
            count       <= next_count;
            almost_full <= (next_count > AF_LEVEL);
        end
    end
endmodule
