// t2_regs: register window of the test shell (offsets 0x00-0x07), unmapped offsets read 0.
module t2_regs (
    input  logic        clk,
    input  logic        rst,
    input  logic [6:0]  win_addr,
    input  logic        win_wr,
    input  logic        win_rd,
    input  logic [31:0] win_wdata,
    output logic [31:0] win_rdata,
    output logic        cfg_req,      // CTRL written with bit 0 set (the sequencer ignores it while busy)
    output logic [15:0] thigh,
    output logic [15:0] tlow,
    input  logic        busy,
    input  logic        configured,
    input  logic        valid,
    input  logic        nack,
    input  logic        alarm,
    input  logic [15:0] temp,
    input  logic [15:0] mx,
    input  logic [15:0] mn,
    input  logic [31:0] samples
);
    logic unused_ok;
    assign unused_ok = &{1'b0, win_wdata[31:16], win_wdata[15:1]};

    // CTRL is write-only; writes to RO registers and to unmapped offsets do nothing.
    assign cfg_req = win_wr && (win_addr == 7'd0) && win_wdata[0];

    always_ff @(posedge clk) begin
        if (rst) begin
            thigh <= 16'd8192;
            tlow  <= 16'd1280;
        end else if (win_wr) begin
            if (win_addr == 7'd2) thigh <= win_wdata[15:0];
            if (win_addr == 7'd3) tlow  <= win_wdata[15:0];
        end
    end

    logic [31:0] rd_mux;
    always_comb begin
        rd_mux = 32'd0;
        case (win_addr)
            7'd1:    rd_mux = {27'd0, alarm, nack, valid, configured, busy};
            7'd2:    rd_mux = {16'd0, thigh};
            7'd3:    rd_mux = {16'd0, tlow};
            7'd4:    rd_mux = {16'd0, temp};
            7'd5:    rd_mux = {16'd0, mx};
            7'd6:    rd_mux = {16'd0, mn};
            7'd7:    rd_mux = samples;
            default: rd_mux = 32'd0;   // CTRL reads 0, offsets 0x08-0x7F read 0
        endcase
    end

    // read data is due one cycle after win_rd
    always_ff @(posedge clk) begin
        if (win_rd) win_rdata <= rd_mux;
    end
endmodule
