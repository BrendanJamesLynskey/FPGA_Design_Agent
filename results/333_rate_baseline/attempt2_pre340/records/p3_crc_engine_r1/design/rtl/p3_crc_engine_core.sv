// p3_crc_engine_core: register port (h_*), CRC-32 datapath (one 4-byte word per clock),
// BYTE_COUNT, BUSY_CYCLES, TAIL_LEN, LEDs.
// Readings chosen (spec leaves them open):
//  - a read in the same clock as a write to that register returns the pre-write value
//    (h_rdata is registered at the h_re edge);
//  - led[1] toggles on every write to PUSH4 or PUSH_N, including PUSH_N with TAIL_LEN = 0 (as model.py).
module p3_crc_engine_core #(
    parameter logic [31:0] DESIGN_ID  = 32'd546504705,
    parameter logic [31:0] CRC_INIT   = 32'hFFFFFFFF,
    parameter logic [31:0] CRC_XOROUT = 32'hFFFFFFFF
) (
    input  logic        clk,
    input  logic        rst,          // synchronous, active high
    input  logic        locked,       // MMCM lock, already synchronised to clk
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam logic [31:0] RPOLY = 32'hEDB88320;   // 0x04C11DB7 bit-reflected

    localparam logic [11:0] A_ID = 12'h000, A_BUILD = 12'h004, A_SCRATCH = 12'h008,
                            A_CTRL = 12'h010, A_PUSH4 = 12'h014, A_PUSHN = 12'h018,
                            A_TAIL = 12'h01C, A_CRC = 12'h020, A_BCNT = 12'h024, A_BUSY = 12'h028;

    // BUILD word: USR_ACCESSE2 (a stub reading 0 in simulation)
    logic        ua_cfgclk, ua_valid;
    logic [31:0] build_word;
    USR_ACCESSE2 u_usr_access (.CFGCLK(ua_cfgclk), .DATA(build_word), .DATAVALID(ua_valid));
    logic unused_ua;
    assign unused_ua = &{1'b0, ua_cfgclk, ua_valid};

    // CRC update over the low n bytes of word, bits 7:0 first
    function automatic logic [31:0] crc_upd(input logic [31:0] c_in, input logic [31:0] word,
                                            input logic [2:0] n);
        logic [31:0] c;
        c = c_in;
        for (int i = 0; i < 4; i++) begin
            if (i < int'(n)) begin
                c = c ^ {24'h0, word[8*i +: 8]};
                for (int b = 0; b < 8; b++) c = c[0] ? ((c >> 1) ^ RPOLY) : (c >> 1);
            end
        end
        return c;
    endfunction

    logic [31:0] crc_q, scratch_q, bcnt_q, busy_q;
    logic [1:0]  tail_q;
    logic        led1_q;

    logic wr_push4, wr_pushn;
    assign wr_push4 = h_we && (h_addr == A_PUSH4);
    assign wr_pushn = h_we && (h_addr == A_PUSHN);

    logic [2:0]  n_bytes;
    logic        do_push;
    assign n_bytes = wr_push4 ? 3'd4 : (wr_pushn ? {1'b0, tail_q} : 3'd0);
    assign do_push = (n_bytes != 3'd0);

    logic [31:0] crc_next;
    assign crc_next = crc_upd(crc_q, h_wdata, n_bytes);

    always_ff @(posedge clk) begin
        if (rst) begin
            crc_q     <= CRC_INIT;
            scratch_q <= 32'h0;
            tail_q    <= 2'd0;
            bcnt_q    <= 32'h0;
            busy_q    <= 32'h0;
            led1_q    <= 1'b0;
            h_rdata   <= 32'h0;
        end else begin
            if (h_we && h_addr == A_SCRATCH) scratch_q <= h_wdata;
            if (h_we && h_addr == A_TAIL)    tail_q    <= h_wdata[1:0];
            if (wr_push4 || wr_pushn) led1_q <= ~led1_q;

            if (h_we && h_addr == A_CTRL && h_wdata[0]) begin
                crc_q  <= CRC_INIT;
                bcnt_q <= 32'h0;
                busy_q <= 32'h0;
            end else if (do_push) begin
                crc_q  <= crc_next;
                bcnt_q <= bcnt_q + {29'h0, n_bytes};
                busy_q <= busy_q + 32'd1;
            end

            if (h_re) begin
                case (h_addr)
                    A_ID:      h_rdata <= DESIGN_ID;
                    A_BUILD:   h_rdata <= build_word;
                    A_SCRATCH: h_rdata <= scratch_q;
                    A_TAIL:    h_rdata <= {30'h0, tail_q};
                    A_CRC:     h_rdata <= crc_q ^ CRC_XOROUT;
                    A_BCNT:    h_rdata <= bcnt_q;
                    A_BUSY:    h_rdata <= busy_q;
                    default:   h_rdata <= 32'h0;   // CTRL, write-only and unmapped read 0
                endcase
            end
        end
    end

    assign led            = {led1_q, locked};
    assign sfp_tx_disable = 1'b1;
endmodule
