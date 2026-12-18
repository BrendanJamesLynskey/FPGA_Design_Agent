// Register core of the CRC-32 engine: register map, 4 bytes/clk reflected CRC-32 datapath, counters, LEDs.
module crc32_core #(
    parameter logic [31:0] DESIGN_ID  = 32'h20930001,
    parameter logic [31:0] CRC_POLY   = 32'h04C11DB7,
    parameter logic [31:0] CRC_INIT   = 32'hFFFFFFFF,
    parameter logic [31:0] CRC_XOROUT = 32'hFFFFFFFF
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam logic [11:0] A_ID = 12'h000, A_BUILD = 12'h004, A_SCRATCH = 12'h008, A_CTRL = 12'h010,
                            A_PUSH4 = 12'h014, A_PUSHN = 12'h018, A_TAIL = 12'h01C, A_CRC = 12'h020,
                            A_BYTES = 12'h024, A_BUSY = 12'h028;

    function automatic logic [31:0] rev32(input logic [31:0] v);
        logic [31:0] r;
        for (int i = 0; i < 32; i++) r[i] = v[31-i];
        return r;
    endfunction
    localparam logic [31:0] POLY_R = rev32(CRC_POLY);

    function automatic logic [31:0] crc_byte(input logic [31:0] c, input logic [7:0] b);
        logic [31:0] r;
        r = c ^ {24'b0, b};
        for (int k = 0; k < 8; k++) r = r[0] ? ((r >> 1) ^ POLY_R) : (r >> 1);
        return r;
    endfunction

    assign sfp_tx_disable = 1'b1;

    // BUILD word (USR_ACCESSE2 on hardware, 0 in simulation)
    logic [31:0] build_raw, build_q;
    logic        build_valid;
    USR_ACCESSE2 u_usr (.DATA(build_raw), .DATAVALID(build_valid));
    always_ff @(posedge clk) begin
        if (rst) build_q <= 32'h0;
        else if (build_valid) build_q <= build_raw;
    end

    // Write stage: the write takes effect the clock after h_we.
    logic        wr_v;
    logic [11:0] wr_a;
    logic [31:0] wr_d;
    always_ff @(posedge clk) begin
        if (rst) begin wr_v <= 1'b0; wr_a <= 12'h0; wr_d <= 32'h0; end
        else begin wr_v <= h_we; wr_a <= h_addr; wr_d <= h_wdata; end
    end

    logic [31:0] scratch, crc_r, byte_cnt, busy_cnt;
    logic [1:0]  tail_len;
    logic [24:0] hb;
    logic        any_byte;

    // Combinational next-CRC for a 4-byte push and for a tail push of tail_len (1..3) bytes
    logic [31:0] c0, c1, c2, c3, crc_tail;
    always_comb begin
        c0 = crc_byte(crc_r, wr_d[7:0]);
        c1 = crc_byte(c0, wr_d[15:8]);
        c2 = crc_byte(c1, wr_d[23:16]);
        c3 = crc_byte(c2, wr_d[31:24]);
        case (tail_len)
            2'd1:    crc_tail = c0;
            2'd2:    crc_tail = c1;
            default: crc_tail = c2;
        endcase
    end

    always_ff @(posedge clk) begin
        hb <= rst ? 25'h0 : hb + 25'd1;
        any_byte <= rst ? 1'b0 : (byte_cnt != 32'h0);
        if (rst) begin
            scratch <= 32'h0; tail_len <= 2'd0;
            crc_r <= CRC_INIT; byte_cnt <= 32'h0; busy_cnt <= 32'h0;
        end else if (wr_v) begin
            case (wr_a)
                A_SCRATCH: scratch <= wr_d;
                A_TAIL:    tail_len <= wr_d[1:0];
                A_CTRL: if (wr_d[0]) begin
                    crc_r <= CRC_INIT; byte_cnt <= 32'h0; busy_cnt <= 32'h0;
                end
                A_PUSH4: begin
                    crc_r <= c3;
                    byte_cnt <= byte_cnt + 32'd4;
                    busy_cnt <= busy_cnt + 32'd1;
                end
                A_PUSHN: if (tail_len != 2'd0) begin
                    // reading chosen: TAIL_LEN 0 pushes nothing and counts no busy cycle
                    crc_r <= crc_tail;
                    byte_cnt <= byte_cnt + {30'h0, tail_len};
                    busy_cnt <= busy_cnt + 32'd1;
                end
                default: ;
            endcase
        end
    end

    assign led = {any_byte, hb[24]};

    // Read stage: h_re captured, value sampled next clock and held until the next h_re.
    logic        rd_v;
    logic [11:0] rd_a;
    always_ff @(posedge clk) begin
        if (rst) begin rd_v <= 1'b0; rd_a <= 12'h0; h_rdata <= 32'h0; end
        else begin
            rd_v <= h_re; rd_a <= h_addr;
            if (rd_v) begin
                case (rd_a)
                    A_ID:      h_rdata <= DESIGN_ID;
                    A_BUILD:   h_rdata <= build_q;
                    A_SCRATCH: h_rdata <= scratch;
                    A_TAIL:    h_rdata <= {30'h0, tail_len};
                    A_CRC:     h_rdata <= (byte_cnt == 32'h0) ? 32'h0 : (crc_r ^ CRC_XOROUT);
                    A_BYTES:   h_rdata <= byte_cnt;
                    A_BUSY:    h_rdata <= busy_cnt;
                    default:   h_rdata <= 32'h0;
                endcase
            end
        end
    end
endmodule
