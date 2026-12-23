// p1_clkmeter_core: register file, gate counter (clk, 156.25 MHz ruler), edge counter and LED 0 (clk_c3, 25 MHz).
// Reset model "reprogram": every register has an initial value; rst (power-on, clk domain) restores the same values.
module p1_clkmeter_core #(
    parameter int unsigned GATE_LEN_DEFAULT = 156250000,
    parameter int unsigned GATE_LEN_MIN = 1000,
    parameter int unsigned DESIGN_ID = 546373633,
    parameter int unsigned LED_C3_HALF_PERIOD_CYCLES = 12500000,
    parameter int unsigned LED_REF_HALF_PERIOD_CYCLES = 78125000
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        clk_c3,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    assign sfp_tx_disable = 1'b1;

    // ---------------- clk domain ----------------
    logic [31:0] scratch     = 32'd0;
    logic [31:0] gate_len    = GATE_LEN_DEFAULT;
    logic        led_en      = 1'b0;
    logic        led_en_d    = 1'b0;
    logic        busy        = 1'b0;
    logic        done        = 1'b0;
    logic [31:0] count_r     = 32'd0;
    logic [31:0] gate_actual = 32'd0;
    logic [31:0] meas_done   = 32'd0;
    logic [31:0] gate_lat    = 32'd0;
    logic [31:0] remain      = 32'd0;
    logic        gate_open   = 1'b0;
    logic        hs_req_q    = 1'b0;
    logic [31:0] led1_cnt    = 32'd0;
    logic        led1_q      = 1'b0;

    logic        hs_req;
    logic [31:0] hs_out;
    logic [31:0] build_word;
    logic [31:0] build_sync;
    logic [31:0] build_q = 32'd0;   // static after configuration
    logic        unused_cfgclk;
    logic        unused_datavalid;

    USR_ACCESSE2 u_usr (.CFGCLK(unused_cfgclk), .DATA(build_word), .DATAVALID(unused_datavalid));

    // USR_ACCESS is launched by the configuration clock (CCLK), unrelated to clk: cross it
    // through a recognised synchroniser (the word is static after configuration).
    xpm_cdc_array_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0), .WIDTH(32)) u_build_sync (
        .src_clk(1'b0), .src_in(build_word), .dest_clk(clk), .dest_out(build_sync));

    always_ff @(posedge clk) build_q <= build_sync;

    // Read path. h_rdata shows the addressed register one clock after the sampling edge of h_re
    // (isolated read, which is what jtag_bus needs: it samples h_rdata 2 clocks after its h_re),
    // or two clocks after when another read is adjacent (back-to-back reads then come out
    // in order, one per clock, with a constant two-clock delay). Both are within the 2-clock contract.
    logic        rd_p0 = 1'b0;     // read sampled at the previous edge
    logic        rd_pp = 1'b0;     // read sampled two edges ago
    logic        rd_p1 = 1'b0;     // deferred read, serve now
    logic [11:0] rd_a0 = 12'd0;
    logic [11:0] rd_a1 = 12'd0;
    logic [11:0] sel_a;
    logic [31:0] rd_val;

    assign sel_a = rd_p1 ? rd_a1 : rd_a0;

    always_comb begin
        rd_val = 32'd0;                       // unmapped addresses read 0
        case (sel_a)
            12'h000: rd_val = DESIGN_ID;
            12'h004: rd_val = build_q;
            12'h008: rd_val = scratch;
            12'h010: rd_val = gate_len;
            12'h014: rd_val = {30'd0, led_en, 1'b0};   // START reads back 0
            12'h018: rd_val = {30'd0, done, busy};
            12'h01C: rd_val = count_r;
            12'h020: rd_val = gate_actual;
            12'h024: rd_val = meas_done;
            default: rd_val = 32'd0;
        endcase
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            scratch     <= 32'd0;
            gate_len    <= GATE_LEN_DEFAULT;
            led_en      <= 1'b0;
            led_en_d    <= 1'b0;
            busy        <= 1'b0;
            done        <= 1'b0;
            count_r     <= 32'd0;
            gate_actual <= 32'd0;
            meas_done   <= 32'd0;
            gate_open   <= 1'b0;
            hs_req_q    <= 1'b0;
            led1_cnt    <= 32'd0;
            led1_q      <= 1'b0;
            rd_p0       <= 1'b0;
            rd_pp       <= 1'b0;
            rd_p1       <= 1'b0;
            h_rdata     <= 32'd0;
        end else begin
            led_en_d <= led_en;
            // ---- register writes: take effect the clock after h_we ----
            if (h_we) begin
                case (h_addr)
                    12'h008: scratch <= h_wdata;
                    // clamp at the time of the write; GATE_LEN reads back the clamped value
                    12'h010: gate_len <= (h_wdata < GATE_LEN_MIN) ? GATE_LEN_MIN : h_wdata;
                    12'h014: begin
                        led_en <= h_wdata[1];
                        if (h_wdata[0] && !busy) begin      // accepted START; ignored while BUSY
                            busy      <= 1'b1;
                            done      <= 1'b0;
                            gate_lat  <= gate_len;          // latched at START
                            remain    <= gate_len;
                            gate_open <= 1'b1;
                        end
                    end
                    default: ;                               // RO and unmapped: ignored
                endcase
            end

            // ---- gate: open for exactly gate_lat clk cycles ----
            if (gate_open) begin
                remain <= remain - 32'd1;
                if (remain == 32'd1) gate_open <= 1'b0;
            end

            // ---- result arrives from the clk_c3 domain by the handshake ----
            hs_req_q <= hs_req;
            if (hs_req && !hs_req_q && busy && !gate_open) begin
                count_r     <= hs_out;
                gate_actual <= gate_lat;
                meas_done   <= meas_done + 32'd1;
                busy        <= 1'b0;
                done        <= 1'b1;
            end

            // ---- led[1]: reference clock blink, cleared while LED_EN is 0 ----
            if (!led_en) begin
                led1_cnt <= 32'd0;
                led1_q   <= 1'b0;
            end else if (led1_cnt == LED_REF_HALF_PERIOD_CYCLES - 32'd1) begin
                led1_cnt <= 32'd0;
                led1_q   <= ~led1_q;
            end else begin
                led1_cnt <= led1_cnt + 32'd1;
            end

            // ---- read data ----
            rd_p0 <= h_re;
            rd_pp <= rd_p0;
            rd_p1 <= 1'b0;
            if (rd_p0 && (h_re || rd_pp)) rd_p1 <= 1'b1;   // adjacent read: serve one clock later
            if (rd_p1 || (rd_p0 && !h_re && !rd_pp)) h_rdata <= rd_val;
        end
    end

    // The address pipeline carries no reset: it is only used after rd_p0 is set.
    always_ff @(posedge clk) begin
        rd_a0 <= h_addr;
        rd_a1 <= rd_a0;
    end

    // ---------------- clk -> clk_c3 ----------------
    logic gate_c3;
    logic led_en_c3;

    xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_gate_sync (
        .src_clk(clk), .src_in(gate_open), .dest_clk(clk_c3), .dest_out(gate_c3));

    xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_led_sync (
        .src_clk(clk), .src_in(led_en), .dest_clk(clk_c3), .dest_out(led_en_c3));

    // ---------------- clk_c3 domain ----------------
    logic        gate_q   = 1'b0;
    logic        send     = 1'b0;
    logic [31:0] cnt_run  = 32'd0;
    logic [31:0] cnt_hold = 32'd0;
    logic        hs_rcv;
    logic [31:0] led0_cnt = 32'd0;
    logic        led0_q   = 1'b0;

    always_ff @(posedge clk_c3) begin
        gate_q <= gate_c3;
        // edges counted while the synchronised gate is high
        if (gate_c3) cnt_run <= cnt_run + 32'd1;
        else         cnt_run <= 32'd0;
        // gate fell: freeze the count and send it back by the handshake (no pulse crossing)
        if (!gate_c3 && gate_q) begin
            cnt_hold <= cnt_run;
            send     <= 1'b1;
        end else if (hs_rcv) begin
            send     <= 1'b0;
        end
        // led[0]: 25 MHz blink, cleared while LED_EN is 0
        if (!led_en_c3) begin
            led0_cnt <= 32'd0;
            led0_q   <= 1'b0;
        end else if (led0_cnt == LED_C3_HALF_PERIOD_CYCLES - 32'd1) begin
            led0_cnt <= 32'd0;
            led0_q   <= ~led0_q;
        end else begin
            led0_cnt <= led0_cnt + 32'd1;
        end
    end

    // ---------------- clk_c3 -> clk: COUNT by handshake ----------------
    xpm_cdc_handshake #(.DEST_EXT_HSK(0), .DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0),
                        .SRC_SYNC_FF(3), .WIDTH(32)) u_count_hs (
        .src_clk(clk_c3), .src_in(cnt_hold), .src_send(send), .src_rcv(hs_rcv),
        .dest_clk(clk), .dest_ack(1'b0), .dest_req(hs_req), .dest_out(hs_out));

    // led[0] is gated by LED_EN directly so it is 0 within a clock of LED_EN falling. It is also
    // gated by LED_EN delayed one clock (so a rising LED_EN never shows a stale led0_q at once) and by
    // the synchronised LED_EN. led0_q is cleared only while the synchroniser sees LED_EN low.
    assign led = {led1_q, led0_q & led_en & led_en_d & led_en_c3};
endmodule
