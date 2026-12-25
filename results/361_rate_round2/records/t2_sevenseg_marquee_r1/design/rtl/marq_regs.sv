// Marquee register window: CTRL 0, LENGTH 1, POS 2, DIM 3, MSG0..15 at 0x10..0x1F.
// Unmapped offsets read 0 and ignore writes. Read data is registered (due the cycle after win_rd).
// Only the low byte of the write data is used (every field is at most 8 bits wide).
// Reading chosen: a LENGTH write below the current POS leaves POS as is (not reduced);
// the display and the scroll step take POS modulo LENGTH (as model.py does).
// Reading chosen: a POS write in the same clock as a scroll step wins; the pending step is dropped.
module marq_regs (
    input  logic         clk,
    input  logic         rst,          // synchronous, active high
    input  logic [6:0]   win_addr,
    input  logic         win_wr,
    input  logic         win_rd,
    input  logic [31:0]  win_wdata,
    output logic [31:0]  win_rdata,
    input  logic         tick,         // scroll step
    output logic         scroll_en,
    output logic [4:0]   length,
    output logic [3:0]   pos,
    output logic [2:0]   dim,
    output logic [127:0] msg
);
    logic       dir;
    logic       pend;
    logic [4:0] x1;
    logic [3:0] m_r;
    logic       pos_wr_ok;
    logic [7:0] wd;
    wire        unused_hi = &{1'b0, win_wdata[31:8]};

    assign wd = win_wdata[7:0];

    marq_mod5 u_mod (.x(x1), .len(length), .r(m_r));

    assign pos_wr_ok = win_wr && (win_addr == 7'd2) && ({1'b0, wd[3:0]} < length);

    always_ff @(posedge clk) begin
        if (rst) begin
            scroll_en <= 1'b0;
            dir       <= 1'b0;
            length    <= 5'd8;
            pos       <= 4'd0;
            dim       <= 3'd7;
            msg       <= '0;
            pend      <= 1'b0;
            x1        <= 5'd0;
        end else begin
            // scroll step: stage 1 computes POS +/- 1, stage 2 reduces modulo LENGTH
            pend <= 1'b0;
            if (tick) begin
                pend <= 1'b1;
                if (dir) x1 <= (pos == 4'd0) ? (length - 5'd1) : ({1'b0, pos} - 5'd1);
                else     x1 <= {1'b0, pos} + 5'd1;
            end
            if (pend) pos <= m_r;

            if (win_wr) begin
                if (win_addr == 7'd0) begin
                    scroll_en <= wd[0];
                    dir       <= wd[1];
                end
                if (win_addr == 7'd1 && wd[4:0] >= 5'd1 && wd[4:0] <= 5'd16)
                    length <= wd[4:0];
                if (pos_wr_ok) begin
                    pos  <= wd[3:0];
                    pend <= 1'b0;
                end
                if (win_addr == 7'd3) dim <= wd[2:0];
                if (win_addr[6:4] == 3'b001) msg[{win_addr[3:0], 3'b000} +: 8] <= wd;
            end
        end
    end

    always_ff @(posedge clk) begin
        if (rst) win_rdata <= 32'd0;
        else if (win_rd) begin
            win_rdata <= 32'd0;
            case (win_addr)
                7'd0: win_rdata <= {30'd0, dir, scroll_en};
                7'd1: win_rdata <= {27'd0, length};
                7'd2: win_rdata <= {28'd0, pos};
                7'd3: win_rdata <= {29'd0, dim};
                default: begin
                    if (win_addr[6:4] == 3'b001)
                        win_rdata <= {24'd0, msg[{win_addr[3:0], 3'b000} +: 8]};
                end
            endcase
        end
    end
endmodule
