// p1_clkmeter_core: register file, gate counter, 25 MHz edge counter and LED blinkers.
// clk = refclk (156.25 MHz, the ruler and register bus clock); clk_25mhz = clock under measurement.
module p1_clkmeter_core #(
    parameter int unsigned GATE_LEN_DEFAULT = 156250000,
    parameter int unsigned GATE_LEN_MIN = 1000,
    parameter int unsigned LED0_HALF_PERIOD_CYCLES = 12500000,
    parameter int unsigned LED1_HALF_PERIOD_CYCLES = 78125000,
    parameter logic [31:0] ID_VALUE = 32'd546373633
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    input  logic        clk_25mhz,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam int C0W = $clog2(LED0_HALF_PERIOD_CYCLES + 1);
    localparam int C1W = $clog2(LED1_HALF_PERIOD_CYCLES + 1);
    localparam logic [31:0] GLEN_MIN = GATE_LEN_MIN;

    assign sfp_tx_disable = 1'b1;

    // Registers are word-aligned: h_addr[1:0] is ignored.
    logic [9:0] word;
    logic       unused_ok;
    assign word      = h_addr[11:2];

    // ---------------- BUILD word ----------------
    // USR_ACCESSE2 data is static after configuration, so it is brought into clk by an XPM
    // array synchroniser (no direct path). With SRC_INPUT_REG(0) the synchroniser does not use
    // src_clk, so it is tied to the declared clock clk (CFGCLK is not used as a clock).
    logic [31:0] build_word;
    logic [31:0] build_s;
    logic [31:0] build_q;
    logic        build_valid, build_valid_s;
    logic        cfgclk;
    USR_ACCESSE2 u_usr (.CFGCLK(cfgclk), .DATA(build_word), .DATAVALID(build_valid));
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0), .WIDTH(33)) u_build_sync (
        .src_clk(clk), .src_in({build_valid, build_word}), .dest_clk(clk), .dest_out({build_valid_s, build_s}));
    always_ff @(posedge clk) begin
        if (rst) build_q <= 32'd0;
        else if (build_valid_s) build_q <= build_s;
    end
    assign unused_ok = &{1'b0, h_addr[1:0], cfgclk};

    // ---------------- registers ----------------
    logic [31:0] scratch, gate_len, latched, gcnt, acc;
    logic [31:0] count_q, gate_actual, meas_done;
    logic        led_en, busy, done;

    // clk_25mhz into refclk: 2-flop synchroniser (documented asynchronous crossing) and edge detector
    logic c3_s2, c3_s3;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_c3_sync (
        .src_clk(clk_25mhz), .src_in(clk_25mhz), .dest_clk(clk), .dest_out(c3_s2));
    always_ff @(posedge clk) c3_s3 <= c3_s2;
    logic c3_edge;
    assign c3_edge = c3_s2 & ~c3_s3;

    logic [31:0] gcnt_n, acc_n;
    assign gcnt_n = gcnt + 32'd1;
    assign acc_n  = acc + {31'd0, c3_edge};

    logic wr_gate, wr_ctrl, start;
    assign wr_gate = h_we && (word == 10'd4);
    assign wr_ctrl = h_we && (word == 10'd5);
    assign start   = wr_ctrl && h_wdata[0] && !busy;  // START while BUSY is ignored

    always_ff @(posedge clk) begin
        if (rst) begin
            scratch     <= 32'd0;
            gate_len    <= GATE_LEN_DEFAULT;
            led_en      <= 1'b0;
            busy        <= 1'b0;
            done        <= 1'b0;
            count_q     <= 32'd0;
            gate_actual <= 32'd0;
            meas_done   <= 32'd0;
        end else begin
            if (h_we && word == 10'd2) scratch <= h_wdata;
            if (wr_gate && !busy) gate_len <= (h_wdata < GLEN_MIN) ? GLEN_MIN : h_wdata;  // clamp
            if (wr_ctrl) led_en <= h_wdata[1];
            if (start) begin
                busy <= 1'b1;
                done <= 1'b0;
            end else if (busy && gcnt_n == latched) begin
                // gate closes: results valid, BUSY clears and DONE sets in the same clock
                busy        <= 1'b0;
                done        <= 1'b1;
                count_q     <= acc_n;
                gate_actual <= gcnt_n;
                meas_done   <= meas_done + 32'd1;
            end
        end
    end

    // datapath, no reset needed: loaded at START
    always_ff @(posedge clk) begin
        if (start) begin
            latched <= gate_len;
            gcnt    <= 32'd0;
            acc     <= 32'd0;
        end else if (busy) begin
            gcnt <= gcnt_n;
            acc  <= acc_n;
        end
    end

    // ---------------- register read ----------------
    // Reading shows the addressed register one clock after h_re and holds it until the next h_re.
    always_ff @(posedge clk) begin
        if (rst) h_rdata <= 32'd0;
        else if (h_re) begin
            case (word)
                10'd0:   h_rdata <= ID_VALUE;
                10'd1:   h_rdata <= build_q;
                10'd2:   h_rdata <= scratch;
                10'd4:   h_rdata <= gate_len;
                10'd5:   h_rdata <= {30'd0, led_en, 1'b0};  // START always reads 0
                10'd6:   h_rdata <= {30'd0, done, busy};
                10'd7:   h_rdata <= count_q;
                10'd8:   h_rdata <= gate_actual;
                10'd9:   h_rdata <= meas_done;
                default: h_rdata <= 32'd0;
            endcase
        end
    end

    // ---------------- led[1]: refclk blinker ----------------
    logic [C1W-1:0] c1;
    logic           l1;
    always_ff @(posedge clk) begin
        if (rst || !led_en) begin
            c1 <= '0;
            l1 <= 1'b0;
        end else if (c1 == C1W'(LED1_HALF_PERIOD_CYCLES - 1)) begin
            c1 <= '0;
            l1 <= ~l1;
        end else begin
            c1 <= c1 + 1'b1;
        end
    end

    // ---------------- led[0]: clk_25mhz blinker, LED_EN synchronised into this domain ----------------
    logic en25;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_en_sync (
        .src_clk(clk), .src_in(led_en), .dest_clk(clk_25mhz), .dest_out(en25));
    logic [C0W-1:0] c0 = '0;
    logic           l0 = 1'b0;
    always_ff @(posedge clk_25mhz) begin
        if (!en25) begin
            c0 <= '0;
            l0 <= 1'b0;
        end else if (c0 == C0W'(LED0_HALF_PERIOD_CYCLES - 1)) begin
            c0 <= '0;
            l0 <= ~l0;
        end else begin
            c0 <= c0 + 1'b1;
        end
    end

    assign led = {l1, l0};
endmodule
