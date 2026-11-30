// p3_crc_engine_core: register map and reflected CRC-32 engine, 4 bytes per clock.
module p3_crc_engine_core #(
    parameter logic [31:0] DESIGN_ID = 32'h20930001,
    parameter logic [31:0] CRC_INIT = 32'hFFFFFFFF,
    parameter logic [31:0] CRC_POLY_REFLECTED = 32'hEDB88320,
    parameter logic [31:0] CRC_XOROUT = 32'hFFFFFFFF
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    input  logic [31:0] usr_access,
    output logic [1:0]  led
);
    localparam logic [11:0] A_ID = 12'h000, A_BUILD = 12'h004, A_SCRATCH = 12'h008, A_CTRL = 12'h010,
                            A_PUSH4 = 12'h014, A_PUSHN = 12'h018, A_TAIL = 12'h01C, A_CRC = 12'h020,
                            A_BCNT = 12'h024, A_BUSY = 12'h028;

    logic [31:0] state, bcnt, busy, scratch;
    logic [1:0]  tail;
    logic        init_pend, led1;
    logic [27:0] led_cnt;

    function automatic logic [31:0] crc_byte(input logic [31:0] s, input logic [7:0] b);
        logic [31:0] r;
        r = s ^ {24'd0, b};
        for (int i = 0; i < 8; i++) r = r[0] ? ((r >> 1) ^ CRC_POLY_REFLECTED) : (r >> 1);
        return r;
    endfunction

    logic        is_push4, is_pushn, push;
    logic [2:0]  nbytes;
    logic [31:0] s1, s2, s3, s4, nxt;

    assign is_push4 = h_we && (h_addr == A_PUSH4);
    assign is_pushn = h_we && (h_addr == A_PUSHN) && (tail != 2'd0);
    assign push     = is_push4 || is_pushn;
    assign nbytes   = is_push4 ? 3'd4 : {1'b0, tail};
    assign s1 = crc_byte(state, h_wdata[7:0]);
    assign s2 = crc_byte(s1, h_wdata[15:8]);
    assign s3 = crc_byte(s2, h_wdata[23:16]);
    assign s4 = crc_byte(s3, h_wdata[31:24]);
    always_comb begin
        case (nbytes)
            3'd1:    nxt = s1;
            3'd2:    nxt = s2;
            3'd3:    nxt = s3;
            3'd4:    nxt = s4;
            default: nxt = state;
        endcase
    end

    logic [31:0] rd_mux;
    always_comb begin
        case (h_addr)
            A_ID:      rd_mux = DESIGN_ID;
            A_BUILD:   rd_mux = usr_access;
            A_SCRATCH: rd_mux = scratch;
            A_TAIL:    rd_mux = {30'd0, tail};
            A_CRC:     rd_mux = state ^ CRC_XOROUT;
            A_BCNT:    rd_mux = bcnt;
            A_BUSY:    rd_mux = busy;
            default:   rd_mux = 32'd0;
        endcase
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            state <= CRC_INIT; bcnt <= 32'd0; busy <= 32'd0; scratch <= 32'd0; tail <= 2'd0;
            init_pend <= 1'b0; led1 <= 1'b0; led_cnt <= 28'd0; h_rdata <= 32'd0;
        end else begin
            led_cnt <= led_cnt + 28'd1;
            init_pend <= h_we && (h_addr == A_CTRL) && h_wdata[0];
            // INIT (one clock after the write) wins over a push in that clock (reading chosen: push dropped)
            if (init_pend) begin
                state <= CRC_INIT; bcnt <= 32'd0; busy <= 32'd0;
            end else if (push) begin
                state <= nxt;
                bcnt  <= bcnt + {29'd0, nbytes};
                busy  <= busy + 32'd1;
                led1  <= ~led1;
            end
            if (h_we && (h_addr == A_SCRATCH)) scratch <= h_wdata;
            if (h_we && (h_addr == A_TAIL))    tail <= h_wdata[1:0];
            if (h_re) h_rdata <= rd_mux;
        end
    end

    assign led = {led1, led_cnt[27]};
endmodule
