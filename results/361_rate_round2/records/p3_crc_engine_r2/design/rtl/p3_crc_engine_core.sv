// p3_crc_engine_core: register port, CRC-32 engine (4 bytes per clock), counters, ID/BUILD/SCRATCH.
// Reset model "reprogram": every register has an initial value equal to its reset value.
module p3_crc_engine_core #(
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
    output logic [1:0]  led
);
    // register byte offsets
    localparam logic [11:0] A_ID = 12'h000, A_BUILD = 12'h004, A_SCRATCH = 12'h008, A_CTRL = 12'h010,
                            A_PUSH4 = 12'h014, A_PUSHN = 12'h018, A_TAIL = 12'h01C, A_CRC = 12'h020,
                            A_BCNT = 12'h024, A_BUSY = 12'h028;

    // reflected polynomial
    function automatic logic [31:0] reverse32(input logic [31:0] v);
        logic [31:0] r;
        for (int i = 0; i < 32; i++) r[31-i] = v[i];
        return r;
    endfunction
    localparam logic [31:0] RPOLY = reverse32(CRC_POLY);

    // one byte of reflected CRC
    function automatic logic [31:0] crc_byte(input logic [31:0] c, input logic [7:0] b);
        logic [31:0] r;
        r = c ^ {24'd0, b};
        for (int k = 0; k < 8; k++) r = r[0] ? ((r >> 1) ^ RPOLY) : (r >> 1);
        return r;
    endfunction

    // BUILD word from USR_ACCESSE2 (constant 0 in simulation); static after configuration.
    // Captured in a plain register (no logic) so the only path from the primitive is a direct one.
    logic [31:0] usr_data;
    logic        usr_valid;
    logic        usr_cfgclk;
    USR_ACCESSE2 u_usr (.DATA(usr_data), .DATAVALID(usr_valid), .CFGCLK(usr_cfgclk));

    // led held 0; the terms are constant 0 and only consume the primitive's unused outputs
    assign led = {2{(usr_cfgclk | usr_valid) & 1'b0}};

    logic [31:0] build_q   = 32'd0;
    logic [31:0] crc_q     = CRC_INIT;
    logic [31:0] bytes_q   = 32'd0;
    logic [31:0] busy_q    = 32'd0;
    logic [31:0] scratch_q = 32'd0;
    logic [1:0]  tail_q    = 2'd0;
    logic [31:0] rdata_q   = 32'd0;

    always_ff @(posedge clk) build_q <= usr_data;

    wire wr_push4 = h_we && (h_addr == A_PUSH4);
    wire wr_pushn = h_we && (h_addr == A_PUSHN) && (tail_q != 2'd0);
    wire wr_init  = h_we && (h_addr == A_CTRL) && h_wdata[0];

    // prefix chain: c1..c4 are the state after 1..4 bytes of h_wdata, bits 7:0 first
    logic [31:0] c1, c2, c3, c4, crc_push;
    always_comb begin
        c1 = crc_byte(crc_q, h_wdata[7:0]);
        c2 = crc_byte(c1, h_wdata[15:8]);
        c3 = crc_byte(c2, h_wdata[23:16]);
        c4 = crc_byte(c3, h_wdata[31:24]);
        if (wr_push4) crc_push = c4;
        else begin
            case (tail_q)
                2'd1:    crc_push = c1;
                2'd2:    crc_push = c2;
                default: crc_push = c3;
            endcase
        end
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            crc_q <= CRC_INIT; bytes_q <= 32'd0; busy_q <= 32'd0;
            scratch_q <= 32'd0; tail_q <= 2'd0; rdata_q <= 32'd0;
        end else begin
            if (wr_init) begin
                crc_q <= CRC_INIT; bytes_q <= 32'd0; busy_q <= 32'd0;
            end else if (wr_push4 || wr_pushn) begin
                crc_q  <= crc_push;
                busy_q <= busy_q + 32'd1;
                bytes_q <= bytes_q + (wr_push4 ? 32'd4 : {30'd0, tail_q});
            end
            if (h_we && h_addr == A_SCRATCH) scratch_q <= h_wdata;
            if (h_we && h_addr == A_TAIL)    tail_q <= h_wdata[1:0];  // only bits 1:0 stored
            // Reading choice: a same-clock write and read: the read sees the state before the write.
            if (h_re) begin
                case (h_addr)
                    A_ID:      rdata_q <= DESIGN_ID;
                    A_BUILD:   rdata_q <= build_q;
                    A_SCRATCH: rdata_q <= scratch_q;
                    A_TAIL:    rdata_q <= {30'd0, tail_q};
                    A_CRC:     rdata_q <= crc_q ^ CRC_XOROUT;
                    A_BCNT:    rdata_q <= bytes_q;
                    A_BUSY:    rdata_q <= busy_q;
                    default:   rdata_q <= 32'd0;  // CTRL, PUSH4, PUSH_N and unmapped read 0
                endcase
            end
        end
    end
    assign h_rdata = rdata_q;
endmodule
