// Register core: JTAG-bus register port, 4-byte-per-clock reflected CRC-32, LEDs.
module p3_crc_engine_core #(
    parameter logic [31:0] DESIGN_ID   = 32'h20930001,
    parameter logic [31:0] CRC_POLY    = 32'h04C11DB7,
    parameter logic [31:0] CRC_INIT    = 32'hFFFFFFFF,
    parameter logic [31:0] CRC_XOROUT  = 32'hFFFFFFFF,
    parameter int          HB_HALF     = 78125000,   // clk cycles per heartbeat half period (156.25 MHz, ~1 Hz)
    parameter int          STRETCH_W   = 20          // led[1] stretch = 2**STRETCH_W - 1 clocks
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
    // ---- reflected polynomial ----
    function automatic logic [31:0] reflect32(input logic [31:0] v);
        logic [31:0] r;
        for (int i = 0; i < 32; i++) r[31-i] = v[i];
        return r;
    endfunction
    localparam logic [31:0] RPOLY = reflect32(CRC_POLY);

    function automatic logic [31:0] crc_byte(input logic [31:0] c, input logic [7:0] d);
        logic [31:0] x;
        x = c ^ {24'd0, d};
        for (int i = 0; i < 8; i++) x = x[0] ? ((x >> 1) ^ RPOLY) : (x >> 1);
        return x;
    endfunction

    // ---- address decode (only h_addr[11:2]; the low two bits are ignored) ----
    logic [9:0] a;
    logic       unused_lo;
    assign a = h_addr[11:2];
    assign unused_lo = &{1'b0, h_addr[1:0]};
    localparam logic [9:0] A_ID = 10'd0, A_BUILD = 10'd1, A_SCRATCH = 10'd2, A_CTRL = 10'd4,
                           A_PUSH4 = 10'd5, A_PUSHN = 10'd6, A_TAIL = 10'd7, A_CRC = 10'd8,
                           A_BC = 10'd9, A_BUSY = 10'd10;

    logic [31:0] build_raw;
    logic        build_valid;
    logic [31:0] build_word;
    logic [31:0] build_cap;
    logic        build_vcap;
    logic [32:0] build_sync;
    USR_ACCESSE2 u_usr (.DATA(build_raw), .DATAVALID(build_valid));
    // The USR_ACCESS word is static after configuration but is launched by the
    // configuration clock (CCLK): cross it into clk through a named synchroniser
    // (its XPM constraint covers the first stage), then capture.
    xpm_cdc_array_single #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0),
                           .SRC_INPUT_REG(0), .WIDTH(33)) u_build_sync (
        .src_clk (1'b0),
        .src_in  ({build_valid, build_raw}),
        .dest_clk(clk),
        .dest_out(build_sync)
    );
    always_ff @(posedge clk) begin
        build_cap  <= build_sync[31:0];
        build_vcap <= build_sync[32];
    end
    assign build_word = build_vcap ? build_cap : 32'd0;

    logic [31:0] crc_q, bc_q, busy_q, scratch_q;
    logic [1:0]  tail_q;

    // CRC stages after 1..4 bytes of h_wdata (bits 7:0 first)
    logic [31:0] s1, s2, s3, s4, nxt;
    assign s1 = crc_byte(crc_q, h_wdata[7:0]);
    assign s2 = crc_byte(s1, h_wdata[15:8]);
    assign s3 = crc_byte(s2, h_wdata[23:16]);
    assign s4 = crc_byte(s3, h_wdata[31:24]);

    logic push4, pushn, push_go, init_wr;
    assign push4   = h_we && (a == A_PUSH4);
    assign pushn   = h_we && (a == A_PUSHN) && (tail_q != 2'd0);   // N=0: nothing changes
    assign push_go = push4 || pushn;
    assign init_wr = h_we && (a == A_CTRL) && h_wdata[0];

    always_comb begin
        nxt = s4;
        if (!push4) begin
            case (tail_q)
                2'd1:    nxt = s1;
                2'd2:    nxt = s2;
                default: nxt = s3;
            endcase
        end
    end

    logic [2:0] nbytes;
    assign nbytes = push4 ? 3'd4 : {1'b0, tail_q};

    always_ff @(posedge clk) begin
        if (rst) begin
            crc_q     <= CRC_INIT;
            bc_q      <= 32'd0;
            busy_q    <= 32'd0;
            scratch_q <= 32'd0;
            tail_q    <= 2'd0;
        end else begin
            if (init_wr) begin
                crc_q  <= CRC_INIT;
                bc_q   <= 32'd0;
                busy_q <= 32'd0;
            end else if (push_go) begin
                crc_q  <= nxt;
                bc_q   <= bc_q + {29'd0, nbytes};
                busy_q <= busy_q + 32'd1;
            end
            if (h_we && a == A_SCRATCH) scratch_q <= h_wdata;
            if (h_we && a == A_TAIL)    tail_q    <= h_wdata[1:0];   // upper bits ignored
        end
    end

    // ---- read: h_rdata loads on h_re, holds until next h_re; INIT bit reads 0, WO read 0 ----
    always_ff @(posedge clk) begin
        if (rst) h_rdata <= 32'd0;
        else if (h_re) begin
            case (a)
                A_ID:      h_rdata <= DESIGN_ID;
                A_BUILD:   h_rdata <= build_word;
                A_SCRATCH: h_rdata <= scratch_q;
                A_TAIL:    h_rdata <= {30'd0, tail_q};
                A_CRC:     h_rdata <= crc_q ^ CRC_XOROUT;
                A_BC:      h_rdata <= bc_q;
                A_BUSY:    h_rdata <= busy_q;
                default:   h_rdata <= 32'd0;
            endcase
        end
    end

    // ---- LEDs ----
    logic [26:0]          hb_cnt;
    logic                 hb_q;
    logic [STRETCH_W-1:0] str_cnt;
    always_ff @(posedge clk) begin
        if (rst) begin
            hb_cnt  <= 27'd0;
            hb_q    <= 1'b0;
            str_cnt <= '0;
        end else begin
            if (hb_cnt == 27'(HB_HALF - 1)) begin
                hb_cnt <= 27'd0;
                hb_q   <= ~hb_q;
            end else hb_cnt <= hb_cnt + 27'd1;
            if (push_go) str_cnt <= '1;
            else if (str_cnt != '0) str_cnt <= str_cnt - 1'b1;
        end
    end
    assign led = {str_cnt != '0, hb_q};
    assign sfp_tx_disable = 1'b1;
endmodule
