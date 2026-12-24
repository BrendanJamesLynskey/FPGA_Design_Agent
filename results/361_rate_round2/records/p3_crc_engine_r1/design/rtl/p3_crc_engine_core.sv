// Register core of the CRC-32 engine: register map 0x000..0x028, parallel reflected CRC-32.
// Host register port in the clk domain: write takes effect the clock after h_we;
// h_rdata is loaded 1 clock after h_re and holds until the next h_re.
module p3_crc_engine_core (
    input  logic        clk,
    input  logic        rst,        // active high, synchronous
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam logic [31:0] DESIGN_ID = 32'h20930001;
    localparam logic [31:0] POLY      = 32'hEDB88320;  // reflected 0x04C11DB7

    // One byte, bit 0 first.
    function automatic logic [31:0] step8(input logic [31:0] c, input logic [7:0] b);
        logic [31:0] x;
        x = c ^ {24'h0, b};
        for (int k = 0; k < 8; k++) x = x[0] ? ((x >> 1) ^ POLY) : (x >> 1);
        return x;
    endfunction

    // First n bytes (0..4) of d, byte 7:0 first.
    function automatic logic [31:0] crc_upd(input logic [31:0] s, input logic [31:0] d, input logic [2:0] n);
        logic [31:0] c;
        c = s;
        if (n >= 3'd1) c = step8(c, d[7:0]);
        if (n >= 3'd2) c = step8(c, d[15:8]);
        if (n >= 3'd3) c = step8(c, d[23:16]);
        if (n >= 3'd4) c = step8(c, d[31:24]);
        return c;
    endfunction

    // USR_ACCESS word is static after configuration; it is taken into clk by a
    // synchroniser (its scoped XPM constraint removes the CCLK->clk path from timing).
    logic [31:0] build_raw, build_word;
    logic        unused_cfgclk, unused_datavalid;
    USR_ACCESSE2 u_usr (.CFGCLK(unused_cfgclk), .DATA(build_raw), .DATAVALID(unused_datavalid));
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0),
                           .SRC_INPUT_REG(0), .WIDTH(32)) u_build_sync (
        .src_clk(clk), .src_in(build_raw), .dest_clk(clk), .dest_out(build_word)
    );

    logic [31:0] crc_state, byte_count, busy_cycles, scratch;
    logic [1:0]  tail_len;

    logic wr_ctrl, wr_push4, wr_pushn, init, push4, pushn;
    always_comb begin
        wr_ctrl  = h_we && (h_addr == 12'h010);
        wr_push4 = h_we && (h_addr == 12'h014);
        wr_pushn = h_we && (h_addr == 12'h018);
        init     = wr_ctrl && h_wdata[0];
        push4    = wr_push4;
        pushn    = wr_pushn && (tail_len != 2'd0);
    end

    logic [2:0] n_eff;
    always_comb n_eff = push4 ? 3'd4 : {1'b0, tail_len};

    logic [31:0] rd_mux;
    always_comb begin
        // Reads of write-only (CTRL, PUSH4, PUSH_N) and unmapped addresses return 0.
        case (h_addr)
            12'h000: rd_mux = DESIGN_ID;
            12'h004: rd_mux = build_word;
            12'h008: rd_mux = scratch;
            12'h01C: rd_mux = {30'h0, tail_len};
            12'h020: rd_mux = crc_state ^ 32'hFFFFFFFF;
            12'h024: rd_mux = byte_count;
            12'h028: rd_mux = busy_cycles;
            default: rd_mux = 32'h0;
        endcase
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            crc_state   <= 32'hFFFFFFFF;
            byte_count  <= 32'h0;
            busy_cycles <= 32'h0;
            scratch     <= 32'h0;
            tail_len    <= 2'd0;
            h_rdata     <= 32'h0;
        end else begin
            // A read in the same clock as a write returns the value before the write.
            if (h_re) h_rdata <= rd_mux;
            if (h_we && (h_addr == 12'h008)) scratch  <= h_wdata;
            if (h_we && (h_addr == 12'h01C)) tail_len <= h_wdata[1:0];
            if (init) begin
                crc_state   <= 32'hFFFFFFFF;
                byte_count  <= 32'h0;
                busy_cycles <= 32'h0;
            end else if (push4 || pushn) begin
                crc_state   <= crc_upd(crc_state, h_wdata, n_eff);
                byte_count  <= byte_count + {29'h0, n_eff};
                busy_cycles <= busy_cycles + 32'd1;
            end
        end
    end

    assign led            = 2'b00;
    assign sfp_tx_disable = 1'b1;
endmodule
