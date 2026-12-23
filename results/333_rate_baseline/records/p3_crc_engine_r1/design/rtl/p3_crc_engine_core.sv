// Register core: common map ID/BUILD/SCRATCH, CTRL, PUSH4, PUSH_N, TAIL_LEN, CRC, BYTE_COUNT, BUSY_CYCLES,
// 4-byte-per-clock reflected CRC-32 datapath, heartbeat and busy LEDs.
// Reset model reprogram: every register has an initial value equal to its reset value.
// Assumption (spec): h_we and h_re are never asserted in the same clock.
module p3_crc_engine_core #(
    parameter logic [31:0] DESIGN_ID = 32'd546504705,
    parameter logic [31:0] CRC_POLY = 32'd79764919,
    parameter logic [31:0] CRC_INIT = 32'd4294967295,
    parameter logic [31:0] CRC_XOR_OUT = 32'd4294967295,
    parameter int HEARTBEAT_HALF_PERIOD_CYCLES = 78125000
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
    localparam logic [11:0] A_ID = 12'h000, A_BUILD = 12'h004, A_SCRATCH = 12'h008, A_CTRL = 12'h010,
                            A_PUSH4 = 12'h014, A_PUSHN = 12'h018, A_TAIL = 12'h01C, A_CRC = 12'h020,
                            A_BYTES = 12'h024, A_BUSY = 12'h028;

    // Reflected polynomial: bit-reverse of CRC_POLY.
    function automatic logic [31:0] rev32(input logic [31:0] v);
        logic [31:0] r;
        for (int i = 0; i < 32; i++) r[31-i] = v[i];
        return r;
    endfunction
    localparam logic [31:0] RPOLY = rev32(CRC_POLY);

    // Process the low n bytes (0..4) of w, bits 7:0 first.
    function automatic logic [31:0] crc_step(input logic [31:0] c_in, input logic [31:0] w, input logic [2:0] n);
        logic [31:0] c;
        c = c_in;
        for (int b = 0; b < 4; b++) begin
            if (3'(b) < n) begin
                c = c ^ {24'h0, w[8*b +: 8]};
                for (int k = 0; k < 8; k++) c = c[0] ? ((c >> 1) ^ RPOLY) : (c >> 1);
            end
        end
        return c;
    endfunction

    // USR_ACCESS word of the bitstream (0 in simulation: the stand-in drives 0).
    // The primitive output is in the configuration clock domain and static after configuration:
    // it enters clk through a synchroniser (xpm_cdc_array_single), no logic on the CCLK path.
    logic        usr_valid;
    logic [31:0] usr_data;
    USR_ACCESSE2 u_usr (.DATA(usr_data), .DATAVALID(usr_valid));
    logic        usr_valid_q;
    logic [31:0] usr_data_q;
    xpm_cdc_array_single #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0), .WIDTH(33)
    ) u_usr_sync (
        .src_clk (1'b0),
        .src_in  ({usr_valid, usr_data}),
        .dest_clk(clk),
        .dest_out({usr_valid_q, usr_data_q})
    );
    logic [31:0] build_word;
    assign build_word = usr_valid_q ? usr_data_q : 32'h0;

    logic [31:0] scratch    = 32'h0;
    logic [1:0]  tail_len   = 2'd0;
    logic [31:0] crc_q      = CRC_INIT;   // raw state, the CRC register reads crc_q ^ CRC_XOR_OUT
    logic [31:0] byte_count = 32'h0;
    logic [31:0] busy_cnt   = 32'h0;

    logic sel_scratch, sel_ctrl, sel_push4, sel_pushn, sel_tail;
    assign sel_scratch = h_we && (h_addr == A_SCRATCH);
    assign sel_ctrl    = h_we && (h_addr == A_CTRL);
    assign sel_push4   = h_we && (h_addr == A_PUSH4);
    assign sel_pushn   = h_we && (h_addr == A_PUSHN);
    assign sel_tail    = h_we && (h_addr == A_TAIL);

    logic        do_init;
    logic [2:0]  push_n;
    assign do_init = sel_ctrl && h_wdata[0];
    // PUSH4 processes 4 bytes; PUSH_N processes TAIL_LEN bytes (0 pushes nothing).
    assign push_n  = sel_push4 ? 3'd4 : (sel_pushn ? {1'b0, tail_len} : 3'd0);

    always_ff @(posedge clk) begin
        if (rst) begin
            scratch    <= 32'h0;
            tail_len   <= 2'd0;
            crc_q      <= CRC_INIT;
            byte_count <= 32'h0;
            busy_cnt   <= 32'h0;
        end else begin
            if (sel_scratch) scratch  <= h_wdata;
            if (sel_tail)    tail_len <= h_wdata[1:0];   // only bits 1:0 stored
            if (do_init) begin
                crc_q      <= 32'hFFFFFFFF;               // CTRL INIT: state 0xFFFFFFFF
                byte_count <= 32'h0;
                busy_cnt   <= 32'h0;
            end else if (push_n != 3'd0) begin
                crc_q      <= crc_step(crc_q, h_wdata, push_n);
                byte_count <= byte_count + 32'(push_n);
                busy_cnt   <= busy_cnt + 32'd1;
            end
        end
    end

    // Read data: sampled at h_re (one clock), held until the next h_re. PUSH4, PUSH_N, CTRL and unmapped read 0.
    logic [31:0] rd_mux;
    always_comb begin
        rd_mux = 32'h0;
        case (h_addr)
            A_ID:      rd_mux = DESIGN_ID;
            A_BUILD:   rd_mux = build_word;
            A_SCRATCH: rd_mux = scratch;
            A_TAIL:    rd_mux = {30'h0, tail_len};
            A_CRC:     rd_mux = crc_q ^ CRC_XOR_OUT;
            A_BYTES:   rd_mux = byte_count;
            A_BUSY:    rd_mux = busy_cnt;
            default:   rd_mux = 32'h0;
        endcase
    end

    logic [31:0] rdata_q = 32'h0;
    always_ff @(posedge clk) begin
        if (rst)       rdata_q <= 32'h0;
        else if (h_re) rdata_q <= rd_mux;
    end
    assign h_rdata = rdata_q;

    // Heartbeat: led[0] toggles every HEARTBEAT_HALF_PERIOD_CYCLES clocks.
    localparam int HB_W = (HEARTBEAT_HALF_PERIOD_CYCLES > 1) ? $clog2(HEARTBEAT_HALF_PERIOD_CYCLES) : 1;
    logic [HB_W-1:0] hb_cnt = '0;
    logic            hb     = 1'b0;
    always_ff @(posedge clk) begin
        if (rst) begin
            hb_cnt <= '0;
            hb     <= 1'b0;
        end else if (hb_cnt == HB_W'(HEARTBEAT_HALF_PERIOD_CYCLES - 1)) begin
            hb_cnt <= '0;
            hb     <= ~hb;
        end else begin
            hb_cnt <= hb_cnt + 1'b1;
        end
    end

    assign led = {|busy_cnt, hb};
endmodule
