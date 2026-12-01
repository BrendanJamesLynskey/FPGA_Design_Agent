// Register core: CRC-32 engine (4 bytes per clock), counters, register map.
module p3_crc_engine_core #(
    parameter logic [31:0] DESIGN_ID = 32'h20930001,
    parameter logic [31:0] CRC_POLY_REFLECTED = 32'hEDB88320
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    /* verilator lint_off UNUSEDSIGNAL */
    input  logic [11:0] h_addr,   // bits 1:0 unused: registers sit on 4-byte steps
    /* verilator lint_on UNUSEDSIGNAL */
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    input  logic [31:0] build_word,
    output logic [1:0]  led
);
    localparam logic [9:0] A_ID = 10'd0, A_BUILD = 10'd1, A_SCRATCH = 10'd2, A_CTRL = 10'd4,
                           A_PUSH4 = 10'd5, A_PUSHN = 10'd6, A_TAIL = 10'd7, A_CRC = 10'd8,
                           A_BYTES = 10'd9, A_BUSY = 10'd10;

    logic [31:0] crc_state, scratch, bytes_cnt, busy_cnt;
    logic [1:0]  tail_len;
    logic        led1;

    function automatic logic [31:0] crc_byte(input logic [31:0] s, input logic [7:0] b);
        logic [31:0] r;
        r = s ^ {24'h0, b};
        for (int k = 0; k < 8; k++) r = r[0] ? ((r >> 1) ^ CRC_POLY_REFLECTED) : (r >> 1);
        return r;
    endfunction

    logic [9:0] word_addr;
    assign word_addr = h_addr[11:2];

    logic wr_init, wr_push4, wr_pushn;
    assign wr_init  = h_we && (word_addr == A_CTRL) && h_wdata[0];
    assign wr_push4 = h_we && (word_addr == A_PUSH4);
    assign wr_pushn = h_we && (word_addr == A_PUSHN) && (tail_len != 2'd0);

    // Push networks (combinational from state)
    logic [31:0] next4, nextn;
    always_comb begin
        next4 = crc_state;
        for (int i = 0; i < 4; i++) next4 = crc_byte(next4, h_wdata[8*i +: 8]);
        nextn = crc_state;
        for (int i = 0; i < 3; i++)
            if (i < int'(tail_len)) nextn = crc_byte(nextn, h_wdata[8*i +: 8]);
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            crc_state <= 32'hFFFFFFFF;
            scratch   <= 32'h0;
            tail_len  <= 2'd0;
            bytes_cnt <= 32'h0;
            busy_cnt  <= 32'h0;
            led1      <= 1'b0;
        end else begin
            if (h_we && word_addr == A_SCRATCH) scratch <= h_wdata;
            if (h_we && word_addr == A_TAIL)    tail_len <= h_wdata[1:0];
            if (wr_init) begin
                // INIT wins; a push in the same clock is impossible on one bus write
                crc_state <= 32'hFFFFFFFF;
                bytes_cnt <= 32'h0;
                busy_cnt  <= 32'h0;
            end else if (wr_push4) begin
                crc_state <= next4;
                bytes_cnt <= bytes_cnt + 32'd4;
                busy_cnt  <= busy_cnt + 32'd1;
                led1      <= ~led1;
            end else if (wr_pushn) begin
                crc_state <= nextn;
                bytes_cnt <= bytes_cnt + {30'h0, tail_len};
                busy_cnt  <= busy_cnt + 32'd1;
                led1      <= ~led1;
            end
        end
    end

    // Read: captured from pre-edge state (excludes a same-clock push, includes the previous clock's).
    always_ff @(posedge clk) begin
        if (rst) h_rdata <= 32'h0;
        else if (h_re) begin
            case (word_addr)
                A_ID:      h_rdata <= DESIGN_ID;
                A_BUILD:   h_rdata <= build_word;
                A_SCRATCH: h_rdata <= scratch;
                A_TAIL:    h_rdata <= {30'h0, tail_len};
                A_CRC:     h_rdata <= crc_state ^ 32'hFFFFFFFF;
                A_BYTES:   h_rdata <= bytes_cnt;
                A_BUSY:    h_rdata <= busy_cnt;
                default:   h_rdata <= 32'h0;
            endcase
        end
    end

    assign led = {led1, 1'b1};
endmodule
