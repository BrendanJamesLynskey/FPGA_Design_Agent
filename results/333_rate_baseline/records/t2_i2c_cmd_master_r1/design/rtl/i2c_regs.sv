// i2c_regs: window registers CMD (0), STATUS (1), RXDATA (2), INFO (3).
// CMD is write-only: a write is turned into a one-cycle command strobe (the engine ignores it while BUSY).
module i2c_regs #(
    parameter int QUARTER = 250
) (
    input  logic        clk,
    input  logic        rst,
    input  logic [6:0]  win_addr,
    input  logic        win_wr,
    input  logic        win_rd,
    input  logic [31:0] win_wdata,
    output logic [31:0] win_rdata,
    output logic        cmd_valid,
    output logic [2:0]  cmd_op,
    output logic [7:0]  cmd_data,
    output logic        cmd_nack,
    input  logic        busy,
    input  logic        nack,
    input  logic        owned,
    input  logic [7:0]  rxdata
);
    assign cmd_valid = win_wr && (win_addr == 7'd0);
    assign cmd_op    = win_wdata[2:0];
    assign cmd_data  = win_wdata[15:8];
    assign cmd_nack  = win_wdata[16];

    logic [31:0] rd_mux;
    always_comb begin
        rd_mux = 32'd0;
        case (win_addr)
            7'd1:    rd_mux = {29'd0, owned, nack, busy};
            7'd2:    rd_mux = {24'd0, rxdata};
            7'd3:    rd_mux = 32'(QUARTER) & 32'h0000_FFFF;
            default: rd_mux = 32'd0;   // CMD reads 0, unmapped read 0
        endcase
    end

    always_ff @(posedge clk) begin
        if (rst)         win_rdata <= 32'd0;
        else if (win_rd) win_rdata <= rd_mux;
    end

    logic unused_ok;
    assign unused_ok = &{1'b0, win_wdata[31:17], win_wdata[7:3]};
endmodule
