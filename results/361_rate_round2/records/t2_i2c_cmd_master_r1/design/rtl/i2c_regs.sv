// i2c_regs: shell window decode. CMD 0 (WO), STATUS 1, RXDATA 2, INFO 3; 0x04-0x7F read 0, writes ignored.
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
    output logic [16:0] cmd_data,
    input  logic        st_busy,
    input  logic        st_nack,
    input  logic        st_owned,
    input  logic [7:0]  rxdata
);
    assign cmd_valid = win_wr && (win_addr == 7'd0);
    assign cmd_data  = win_wdata[16:0];

    logic [31:0] rd_mux;
    always_comb begin
        rd_mux = 32'd0;
        case (win_addr)
            7'd1:    rd_mux = {29'd0, st_owned, st_nack, st_busy};
            7'd2:    rd_mux = {24'd0, rxdata};
            7'd3:    rd_mux = 32'(QUARTER) & 32'h0000_FFFF;
            default: rd_mux = 32'd0;
        endcase
    end

    // win_rdata due one cycle after win_rd
    always_ff @(posedge clk) begin
        if (rst)         win_rdata <= 32'd0;
        else if (win_rd) win_rdata <= rd_mux;
    end

    logic [14:0] unused_wdata_hi;
    assign unused_wdata_hi = win_wdata[31:17];
endmodule
