// p3_crc_engine_core: register core of the CRC-32 engine (4 bytes per clock) behind the h_* register port.
// Reset model: reprogram. No reset input; every register takes its initial value at configuration.
module p3_crc_engine_core #(
    parameter logic [31:0] CRC_POLY   = 32'h04C11DB7,  // normal form; the datapath uses the reflected form
    parameter logic [31:0] CRC_INIT   = 32'hFFFFFFFF,
    parameter logic [31:0] CRC_XOROUT = 32'hFFFFFFFF,
    parameter logic [31:0] DESIGN_ID  = 32'h20930001
) (
    input  logic        clk,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led        // both 0 here; the top shows MMCM locked on led[0]
);
    // reflected polynomial (bit reversal of CRC_POLY)
    function automatic logic [31:0] rev32(input logic [31:0] v);
        logic [31:0] r;
        for (int i = 0; i < 32; i++) r[i] = v[31 - i];
        return r;
    endfunction

    localparam logic [31:0] RPOLY = rev32(CRC_POLY);

    // CRC update by n bytes (n = 1..4), bits 7:0 of d first
    function automatic logic [31:0] crc_upd(input logic [31:0] c_in, input logic [31:0] d, input int n);
        logic [31:0] c;
        c = c_in;
        for (int b = 0; b < n; b++) begin
            c = c ^ {24'd0, d[8*b +: 8]};
            for (int k = 0; k < 8; k++) c = c[0] ? ((c >> 1) ^ RPOLY) : (c >> 1);
        end
        return c;
    endfunction

    // register addresses
    localparam logic [11:0] A_ID = 12'h000, A_BUILD = 12'h004, A_SCRATCH = 12'h008, A_CTRL = 12'h010,
                            A_PUSH4 = 12'h014, A_PUSHN = 12'h018, A_TAIL = 12'h01C, A_CRC = 12'h020,
                            A_BCNT = 12'h024, A_BUSY = 12'h028;

    // BUILD word (USR_ACCESS). The word is static after configuration and is launched by
    // the configuration clock (CFGCLK), so it enters the clk domain through a CDC
    // synchroniser (no source register: DATA is quasi-static).
    logic [31:0] usr_data;
    logic        usr_valid;
    logic        usr_cfgclk;
    USR_ACCESSE2 u_usr (.CFGCLK(usr_cfgclk), .DATA(usr_data), .DATAVALID(usr_valid));

    logic [31:0] build_q;
    xpm_cdc_array_single #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0), .WIDTH(32)
    ) u_build_cdc (
        .src_clk(usr_cfgclk), .src_in(usr_data), .dest_clk(clk), .dest_out(build_q)
    );

    // stage 1: capture of the bus strobes (a write takes effect the clock after h_we)
    logic        we_q = 1'b0;
    logic        re_q = 1'b0;
    logic [11:0] wa_q = '0;
    logic [11:0] ra_q = '0;
    logic [31:0] wd_q = '0;

    logic [31:0] scratch = '0;
    logic [1:0]  tail    = '0;
    logic [31:0] crc     = CRC_INIT;  // raw state, final XOR applied on read
    logic [31:0] bcnt    = '0;
    logic [31:0] busy    = '0;
    logic [31:0] rdata_q = '0;

    logic is_init, is_push4, is_pushn;
    always_comb begin
        is_init  = we_q && (wa_q == A_CTRL) && wd_q[0];
        is_push4 = we_q && (wa_q == A_PUSH4);
        is_pushn = we_q && (wa_q == A_PUSHN) && (tail != 2'd0);
    end

    logic [31:0] crc4, crc1, crc2, crc3, crc_tail;
    always_comb begin
        crc4 = crc_upd(crc, wd_q, 4);
        crc1 = crc_upd(crc, wd_q, 1);
        crc2 = crc_upd(crc, wd_q, 2);
        crc3 = crc_upd(crc, wd_q, 3);
        case (tail)
            2'd1:    crc_tail = crc1;
            2'd2:    crc_tail = crc2;
            default: crc_tail = crc3;
        endcase
    end

    always_ff @(posedge clk) begin
        we_q <= h_we;
        re_q <= h_re;
        if (h_we) begin wa_q <= h_addr; wd_q <= h_wdata; end
        if (h_re) ra_q <= h_addr;

        if (we_q && wa_q == A_SCRATCH) scratch <= wd_q;
        if (we_q && wa_q == A_TAIL)    tail <= wd_q[1:0];  // only bits 1:0 stored

        if (is_init) begin   // INIT wins; a push in the same clock is the same single write, so it is dropped
            crc  <= CRC_INIT;
            bcnt <= '0;
            busy <= '0;
        end else if (is_push4) begin
            crc  <= crc4;
            bcnt <= bcnt + 32'd4;
            busy <= busy + 32'd1;
        end else if (is_pushn) begin
            crc  <= crc_tail;
            bcnt <= bcnt + {30'd0, tail};
            busy <= busy + 32'd1;
        end

        if (re_q) begin   // h_rdata shows the register the clock after the strobe is captured, then holds
            case (ra_q)
                A_ID:      rdata_q <= DESIGN_ID;
                A_BUILD:   rdata_q <= build_q;
                A_SCRATCH: rdata_q <= scratch;
                A_TAIL:    rdata_q <= {30'd0, tail};
                A_CRC:     rdata_q <= crc ^ CRC_XOROUT;
                A_BCNT:    rdata_q <= bcnt;
                A_BUSY:    rdata_q <= busy;
                default:   rdata_q <= 32'd0;   // CTRL reads 0 (INIT self-clears), WO and unmapped read 0
            endcase
        end
    end

    assign h_rdata = rdata_q;
    // CFGCLK and DATAVALID are tied in only so the primitive's outputs are used (always 0)
    assign led = {usr_valid & 1'b0, 1'b0};
endmodule
