// p1_clkmeter_core: register core of the clock frequency meter.
// clk (156.25 MHz ruler / register-bus clock) and clk_c3 (25 MHz clock under test) are asynchronous.
// Crossings: gate_en and led_en (clk -> clk_c3) by xpm_cdc_single, count (clk_c3 -> clk) by xpm_cdc_handshake,
// BUILD word (configuration clock -> clk, static after configuration) by xpm_cdc_array_single.
module p1_clkmeter_core #(
    parameter logic [31:0] DESIGN_ID               = 32'h2091_0001,
    parameter logic [31:0] GATE_LEN_DEFAULT        = 32'd156250000,
    parameter logic [31:0] GATE_LEN_MIN            = 32'd1000,
    parameter logic [31:0] LED0_HALF_PERIOD_CYCLES = 32'd12500000,
    parameter logic [31:0] LED1_HALF_PERIOD_CYCLES = 32'd78125000,
    parameter int          SYNC_STAGES             = 3
) (
    input  logic        clk,
    input  logic        clk_c3,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    assign sfp_tx_disable = 1'b1;

    // ---------------- BUILD stamp ----------------
    logic [31:0] build_w;
    logic        cfgclk_w, datavalid_unused;
    USR_ACCESSE2 u_usr (.CFGCLK(cfgclk_w), .DATA(build_w), .DATAVALID(datavalid_unused));
    // The USR_ACCESS word is static after configuration; it enters clk through a CDC array
    // synchroniser, whose first stage is exempt from the 0.4 ns CCLK->clk setup check.
    logic [31:0] build_r;
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0), .WIDTH(32)) u_build_sync (
        .src_clk(cfgclk_w), .src_in(build_w), .dest_clk(clk), .dest_out(build_r));

    // ---------------- clk domain ----------------
    logic [31:0] scratch, gate_len, latched, gate_cnt, count_q, gate_act, meas_done;
    logic        led_en, busy, done, gate_en;
    logic        res_req;
    logic [31:0] res_cnt;
    logic [31:0] led1_cnt;
    logic        led1_r, led1_o;
    logic [31:0] rd_mux;

    always_comb begin
        case (h_addr)
            12'h000: rd_mux = DESIGN_ID;
            12'h004: rd_mux = build_r;
            12'h008: rd_mux = scratch;
            12'h010: rd_mux = gate_len;
            12'h014: rd_mux = {30'd0, led_en, 1'b0};   // START reads back 0
            12'h018: rd_mux = {30'd0, done, busy};
            12'h01C: rd_mux = count_q;
            12'h020: rd_mux = gate_act;
            12'h024: rd_mux = meas_done;
            default: rd_mux = 32'd0;
        endcase
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            scratch   <= 32'd0;
            gate_len  <= GATE_LEN_DEFAULT;
            latched   <= 32'd0;
            gate_cnt  <= 32'd0;
            count_q   <= 32'd0;
            gate_act  <= 32'd0;
            meas_done <= 32'd0;
            led_en    <= 1'b0;
            busy      <= 1'b0;
            done      <= 1'b0;
            gate_en   <= 1'b0;
            h_rdata   <= 32'd0;
            led1_cnt  <= 32'd0;
            led1_r    <= 1'b0;
            led1_o    <= 1'b0;
        end else begin
            // read: data registered at the clock that samples h_re, held until the next h_re
            if (h_re) h_rdata <= rd_mux;

            // gate: gate_en is high for exactly 'latched' clk cycles after START
            if (gate_en) begin
                if (gate_cnt == latched - 32'd1) gate_en <= 1'b0;
                else gate_cnt <= gate_cnt + 32'd1;
            end
            // result arrives from clk_c3 through the handshake after the gate has closed
            if (res_req && busy && !gate_en) begin
                count_q   <= res_cnt;
                gate_act  <= latched;
                meas_done <= meas_done + 32'd1;
                done      <= 1'b1;
                busy      <= 1'b0;
            end

            // writes take effect at the clock that samples h_we
            if (h_we) begin
                case (h_addr)
                    12'h008: scratch <= h_wdata;
                    12'h010: begin
                        // a write while BUSY is ignored; below GATE_LEN_MIN it is stored as GATE_LEN_MIN
                        if (!busy) gate_len <= (h_wdata < GATE_LEN_MIN) ? GATE_LEN_MIN : h_wdata;
                    end
                    12'h014: begin
                        led_en <= h_wdata[1];
                        if (h_wdata[0] && !busy) begin   // START ignored while BUSY
                            busy     <= 1'b1;
                            done     <= 1'b0;
                            gate_en  <= 1'b1;
                            latched  <= gate_len;
                            gate_cnt <= 32'd0;
                        end
                    end
                    default: ;
                endcase
            end

            // led[1]: free-running blink on clk, driven 0 while LED_EN = 0
            if (led1_cnt == LED1_HALF_PERIOD_CYCLES - 32'd1) begin
                led1_cnt <= 32'd0;
                led1_r   <= ~led1_r;
            end else begin
                led1_cnt <= led1_cnt + 32'd1;
            end
            led1_o <= led1_r & led_en;
        end
    end

    // ---------------- crossings ----------------
    logic gate_s, led_en_s;
    xpm_cdc_single #(.DEST_SYNC_FF(SYNC_STAGES), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_gate_sync (
        .src_clk(clk), .src_in(gate_en), .dest_clk(clk_c3), .dest_out(gate_s));
    xpm_cdc_single #(.DEST_SYNC_FF(SYNC_STAGES), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_led_sync (
        .src_clk(clk), .src_in(led_en), .dest_clk(clk_c3), .dest_out(led_en_s));

    // ---------------- clk_c3 domain (initial values: no reset in this domain) ----------------
    logic        gate_q   = 1'b0;
    logic [31:0] c3_cnt   = 32'd0;
    logic        send     = 1'b0;
    logic        rcv;
    logic [31:0] led0_cnt = 32'd0;
    logic        led0_r   = 1'b0;
    logic        led0_o   = 1'b0;

    always_ff @(posedge clk_c3) begin
        gate_q <= gate_s;
        // count rising edges while the synchronised gate is high; first edge of a gate restarts at 1
        if (gate_s) c3_cnt <= gate_q ? c3_cnt + 32'd1 : 32'd1;
        // gate closed: c3_cnt is stable, send it to clk and hold until the handshake returns rcv
        if (gate_q && !gate_s) send <= 1'b1;
        else if (rcv)          send <= 1'b0;

        if (led0_cnt == LED0_HALF_PERIOD_CYCLES - 32'd1) begin
            led0_cnt <= 32'd0;
            led0_r   <= ~led0_r;
        end else begin
            led0_cnt <= led0_cnt + 32'd1;
        end
        led0_o <= led0_r & led_en_s;
    end

    xpm_cdc_handshake #(.DEST_EXT_HSK(0), .DEST_SYNC_FF(SYNC_STAGES), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0),
                        .SRC_SYNC_FF(SYNC_STAGES), .WIDTH(32)) u_count_hs (
        .src_clk(clk_c3), .src_in(c3_cnt), .src_send(send), .src_rcv(rcv),
        .dest_clk(clk), .dest_out(res_cnt), .dest_req(res_req), .dest_ack(1'b0));

    // led[0] is also masked directly by LED_EN (clk domain) so it goes 0 as soon as LED_EN is cleared,
    // without waiting for the clk_c3 synchroniser; the blink itself runs in clk_c3. Output pin only, no flop in between.
    assign led = {led1_o, led0_o & led_en};
endmodule
