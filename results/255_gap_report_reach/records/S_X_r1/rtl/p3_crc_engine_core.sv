// Register core of the CRC-32 engine: common map, CTRL/PUSH4/PUSH_N/TAIL_LEN, CRC, counters, LEDs.
// A write takes effect at the clock edge that samples h_we (visible to a read sampled at the next edge).
// Reading: INIT and a push can never share a clock (one h_we/h_addr bus); the later write wins.
module p3_crc_engine_core #(
    parameter logic [31:0] DESIGN_ID    = 32'd546504705,
    parameter logic [31:0] CRC_POLY     = 32'd79764919,
    parameter logic [31:0] CRC_INIT     = 32'hFFFFFFFF,
    parameter logic [31:0] CRC_XOROUT   = 32'hFFFFFFFF,
    parameter int          TAIL_LEN_WIDTH = 2,
    parameter int          COUNTER_WIDTH  = 32
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    input  logic [31:0] usr_access,     // BUILD word from USR_ACCESSE2 in the top
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam logic [11:0] A_ID = 12'h000, A_BUILD = 12'h004, A_SCRATCH = 12'h008, A_CTRL = 12'h010,
                            A_PUSH4 = 12'h014, A_PUSHN = 12'h018, A_TAIL = 12'h01C, A_CRC = 12'h020,
                            A_BCNT = 12'h024, A_BUSY = 12'h028;

    // bit-reflected polynomial, by generate (a constant wiring, no runtime logic)
    logic [31:0] poly_r;
    for (genvar g = 0; g < 32; g++) begin : g_refl
        assign poly_r[g] = CRC_POLY[31-g];
    end

    // n bytes (0..4) of d, low byte first, through the reflected CRC
    function automatic logic [31:0] crc_bytes(input logic [31:0] s, input logic [31:0] d, input logic [2:0] n);
        logic [31:0] c;
        c = s;
        for (int i = 0; i < 4; i++) begin
            if (3'(i) < n) begin
                c = c ^ {24'd0, d[8*i +: 8]};
                for (int k = 0; k < 8; k++) c = (c >> 1) ^ (c[0] ? poly_r : 32'd0);
            end
        end
        return c;
    endfunction

    logic [31:0]                crc;
    logic [31:0]                scratch;
    logic [TAIL_LEN_WIDTH-1:0]  tail;
    logic [COUNTER_WIDTH-1:0]   bcnt, busy;
    logic [26:0]                hb;

    logic [2:0]  tail_n;
    logic        push4, pushn;
    logic [31:0] crc_p4, crc_pn;

    assign tail_n = 3'(tail);
    assign push4  = h_we && (h_addr == A_PUSH4);
    assign pushn  = h_we && (h_addr == A_PUSHN) && (tail != '0);
    assign crc_p4 = crc_bytes(crc, h_wdata, 3'd4);
    assign crc_pn = crc_bytes(crc, h_wdata, tail_n);

    always_ff @(posedge clk) begin
        if (rst) begin
            crc     <= CRC_INIT;
            scratch <= 32'd0;
            tail    <= '0;
            bcnt    <= '0;
            busy    <= '0;
            hb      <= '0;
            h_rdata <= 32'd0;
        end else begin
            hb <= hb + 27'd1;
            if (h_we && h_addr == A_SCRATCH) scratch <= h_wdata;
            if (h_we && h_addr == A_TAIL)    tail    <= h_wdata[TAIL_LEN_WIDTH-1:0];
            if (h_we && h_addr == A_CTRL && h_wdata[0]) begin
                crc  <= CRC_INIT;
                bcnt <= '0;
                busy <= '0;
            end else if (push4) begin
                crc  <= crc_p4;
                bcnt <= bcnt + COUNTER_WIDTH'(4);
                busy <= busy + COUNTER_WIDTH'(1);
            end else if (pushn) begin
                crc  <= crc_pn;
                bcnt <= bcnt + COUNTER_WIDTH'(tail_n);
                busy <= busy + COUNTER_WIDTH'(1);
            end
            if (h_re) begin
                case (h_addr)
                    A_ID:      h_rdata <= DESIGN_ID;
                    A_BUILD:   h_rdata <= usr_access;
                    A_SCRATCH: h_rdata <= scratch;
                    A_TAIL:    h_rdata <= 32'(tail);
                    A_CRC:     h_rdata <= crc ^ CRC_XOROUT;
                    A_BCNT:    h_rdata <= 32'(bcnt);
                    A_BUSY:    h_rdata <= 32'(busy);
                    default:   h_rdata <= 32'd0;   // CTRL, PUSH4, PUSH_N (WO) and unmapped
                endcase
            end
        end
    end

    assign led            = {~rst, hb[26]};   // led[1]: out of reset = MMCM locked; led[0]: heartbeat
    assign sfp_tx_disable = 1'b1;
endmodule
