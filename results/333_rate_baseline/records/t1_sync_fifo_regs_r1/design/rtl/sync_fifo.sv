// 16 x 8 synchronous FIFO, distributed RAM storage, asynchronous head read.
module sync_fifo #(
    parameter int DEPTH = 16,
    parameter int WIDTH = 8
) (
    input  logic             clk,
    input  logic             rst,        // synchronous, active high
    input  logic             push,       // one-cycle request
    input  logic [WIDTH-1:0] push_data,
    input  logic             pop,        // one-cycle request
    output logic [WIDTH-1:0] head,       // head byte, 0 when empty
    output logic [4:0]       level,
    output logic             full,
    output logic             empty,
    output logic             overflow,   // pulse: push while full
    output logic             underflow   // pulse: pop while empty
);
    localparam int AW = $clog2(DEPTH);

    logic [WIDTH-1:0] mem [DEPTH];
    logic [AW-1:0]    wr_ptr, rd_ptr;

    assign full  = (level == 5'(DEPTH));
    assign empty = (level == 5'd0);
    assign head  = empty ? '0 : mem[rd_ptr];

    // push while full is dropped and flagged even if a pop coincides (spec reading)
    wire do_push = push && !full;
    wire do_pop  = pop && !empty;
    assign overflow  = push && full;
    assign underflow = pop && empty;

    always_ff @(posedge clk) begin
        if (do_push) mem[wr_ptr] <= push_data;
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            wr_ptr <= '0;
            rd_ptr <= '0;
            level  <= 5'd0;
        end else begin
            if (do_push) wr_ptr <= wr_ptr + 1'b1;
            if (do_pop)  rd_ptr <= rd_ptr + 1'b1;
            case ({do_push, do_pop})
                2'b10:   level <= level + 5'd1;
                2'b01:   level <= level - 5'd1;
                default: level <= level;
            endcase
        end
    end
endmodule
