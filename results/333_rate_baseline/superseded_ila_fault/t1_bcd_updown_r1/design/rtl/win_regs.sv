// Shell window register map: COUNT(0) RW, BCD(1) RO, WRAPS(2) RW (write clears), STEP(3) RO; others read 0.
module win_regs (
    input  logic        clk,
    input  logic        rst,         // synchronous, active high
    input  logic [6:0]  win_addr,
    input  logic        win_wr,
    input  logic        win_rd,
    input  logic [31:0] win_wdata,
    output logic [31:0] win_rdata,   // valid the cycle after win_rd
    input  logic [13:0] count,
    input  logic [15:0] bcd,
    input  logic [7:0]  wraps,
    input  logic [3:0]  step,
    output logic        wr_count,
    output logic [31:0] wr_value,
    output logic        wr_wraps
);
    assign wr_count = win_wr && (win_addr == 7'd0);
    assign wr_wraps = win_wr && (win_addr == 7'd2);
    assign wr_value = win_wdata;

    always_ff @(posedge clk) begin
        if (rst) begin
            win_rdata <= '0;
        end else if (win_rd) begin
            case (win_addr)
                7'd0:    win_rdata <= {18'd0, count};
                7'd1:    win_rdata <= {16'd0, bcd};
                7'd2:    win_rdata <= {24'd0, wraps};
                7'd3:    win_rdata <= {28'd0, step};
                default: win_rdata <= 32'd0;
            endcase
        end
    end
endmodule
