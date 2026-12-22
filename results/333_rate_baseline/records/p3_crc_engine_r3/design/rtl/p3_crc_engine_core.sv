// Register core: ID/BUILD/SCRATCH common map plus CRC-32 engine (4 bytes per clock).
// Reading choice (two readings of "read on the clock a write applies"): a write is staged
// one clock (h_we) and applied the clock after; a read samples the state BEFORE that edge,
// so a read that coincides with the apply of an earlier write sees the OLD value (as model.py).
module p3_crc_engine_core (
    input  logic        clk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led
);
    localparam logic [31:0] DESIGN_ID = 32'h20930001;
    localparam logic [31:0] RPOLY     = 32'hEDB88320;  // reflected 0x04C11DB7

    logic unused_ok;
    assign unused_ok = &{1'b0, h_addr[1:0]};  // only h_addr[11:2] is decoded

    // CRC update over the low n bytes of w (n constant at each call), byte 0 first.
    function automatic logic [31:0] crc_bytes(input logic [31:0] s, input logic [31:0] w, input int n);
        logic [31:0] c;
        c = s;
        for (int i = 0; i < 4; i++) begin
            if (i < n) begin
                c = c ^ {24'd0, w[8*i +: 8]};
                for (int k = 0; k < 8; k++)
                    c = c[0] ? ({1'b0, c[31:1]} ^ RPOLY) : {1'b0, c[31:1]};
            end
        end
        return c;
    endfunction

    // BUILD word: USR_ACCESSE2 DATA is launched by the configuration clock and is
    // static after configuration, so it enters clk through a synchroniser
    // (the CCLK->clk path is not a timed single-cycle path).
    logic [31:0] build_raw;
    logic [31:0] build_word;
`ifdef SYNTHESIS
    USR_ACCESSE2 u_usr (.CFGCLK(), .DATA(build_raw), .DATAVALID());
`else
    assign build_raw = 32'd0;
`endif
    xpm_cdc_array_single #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0),
        .SRC_INPUT_REG(0), .WIDTH(32)
    ) u_build_sync (
        .src_clk(1'b0), .src_in(build_raw), .dest_clk(clk), .dest_out(build_word)
    );

    // staged write (applied the clock after h_we)
    logic        wv = 1'b0;
    logic [9:0]  wa = '0;
    logic [31:0] wd = '0;
    always_ff @(posedge clk) begin
        wv <= h_we & ~rst;
        wa <= h_addr[11:2];
        wd <= h_wdata;
    end

    logic [31:0] crc_state = 32'hFFFFFFFF;
    logic [31:0] scratch   = '0;
    logic [1:0]  tail_len  = '0;
    logic [31:0] byte_cnt  = '0;
    logic [31:0] busy_cnt  = '0;
    logic        led1      = 1'b0;

    logic do_init, do_p4, do_pn;
    always_comb begin
        do_init = wv && (wa == 10'd4) && wd[0];
        do_p4   = wv && (wa == 10'd5) && !do_init;
        do_pn   = wv && (wa == 10'd6) && !do_init;
    end

    logic [31:0] c1, c2, c3, c4;
    always_comb begin
        c1 = crc_bytes(crc_state, wd, 1);
        c2 = crc_bytes(crc_state, wd, 2);
        c3 = crc_bytes(crc_state, wd, 3);
        c4 = crc_bytes(crc_state, wd, 4);
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            crc_state <= 32'hFFFFFFFF;
            scratch   <= '0;
            tail_len  <= '0;
            byte_cnt  <= '0;
            busy_cnt  <= '0;
            led1      <= 1'b0;
        end else begin
            if (wv && wa == 10'd2) scratch  <= wd;
            if (wv && wa == 10'd7) tail_len <= wd[1:0];  // bits 31:2 dropped
            if (do_init) begin
                crc_state <= 32'hFFFFFFFF;
                byte_cnt  <= '0;
                busy_cnt  <= '0;
            end else if (do_p4) begin
                crc_state <= c4;
                byte_cnt  <= byte_cnt + 32'd4;
                busy_cnt  <= busy_cnt + 32'd1;
                led1      <= ~led1;
            end else if (do_pn) begin
                led1 <= ~led1;
                if (tail_len != 2'd0) begin
                    case (tail_len)
                        2'd1:    crc_state <= c1;
                        2'd2:    crc_state <= c2;
                        default: crc_state <= c3;
                    endcase
                    byte_cnt <= byte_cnt + {30'd0, tail_len};
                    busy_cnt <= busy_cnt + 32'd1;
                end
            end
        end
    end

    // read: h_rdata shows the addressed register 1 clock after h_re and holds it
    always_ff @(posedge clk) begin
        if (rst) h_rdata <= '0;
        else if (h_re) begin
            case (h_addr[11:2])
                10'd0:   h_rdata <= DESIGN_ID;
                10'd1:   h_rdata <= build_word;
                10'd2:   h_rdata <= scratch;
                10'd7:   h_rdata <= {30'd0, tail_len};
                10'd8:   h_rdata <= crc_state ^ 32'hFFFFFFFF;
                10'd9:   h_rdata <= byte_cnt;
                10'd10:  h_rdata <= busy_cnt;
                default: h_rdata <= 32'd0;  // CTRL, WO registers, unmapped
            endcase
        end
    end

    // led[0]: core out of reset (the top ANDs it with MMCM locked); led[1]: push toggle
    assign led = {led1, ~rst};
endmodule
