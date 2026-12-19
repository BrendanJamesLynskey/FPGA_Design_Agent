// Frequency meter core: register file, gate FSM (ref_clk), c3_clk edge counter and LED dividers.
// Host register port h_* in the clock domain of clk (ref_clk). All crossings are inline here.
module freq_core #(
    parameter int unsigned DEFAULT_GATE_LEN        = 156250000,
    parameter int unsigned MIN_GATE_LEN            = 1000,
    parameter int unsigned DESIGN_ID               = 546373633,
    parameter int unsigned LED0_HALF_PERIOD_CYCLES = 12500000,
    parameter int unsigned LED1_HALF_PERIOD_CYCLES = 78125000,
    parameter int unsigned COUNT_WIDTH             = 32
) (
    input  logic        clk,        // ref_clk, 156.25 MHz
    input  logic        rst,        // active high, synchronous to clk
    input  logic        c3_clk,     // measured clock, 25 MHz
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    assign sfp_tx_disable = 1'b1;

    // ---- BUILD word: USR_ACCESS on hardware, 0 in simulation ----
    // The word is static after configuration; it is taken into clk through a synchroniser
    // stage so no logic sits between the configuration clock and the register read mux.
    logic [31:0] build_raw;
    logic [31:0] build_word;
`ifdef SYNTHESIS
    USR_ACCESSE2 u_usr (.CFGCLK(), .DATA(build_raw), .DATAVALID());
`else
    assign build_raw = 32'd0;
`endif
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0),
                           .WIDTH(32)) u_build (
        .src_clk(1'b0), .src_in(build_raw), .dest_clk(clk), .dest_out(build_word));

    // ---- c3_clk domain: edge counter and LED 0 divider (initial values, no reset) ----
    logic                   gate_s;      // gate_open synchronised into c3_clk
    logic                   gate_d = 1'b0;
    logic [COUNT_WIDTH-1:0] count_c3 = '0;
    logic [COUNT_WIDTH-1:0] cnt_base;
    logic                   valid_c3 = 1'b0;
    logic [31:0]            l0_cnt = 32'd0;
    logic                   l0 = 1'b0;

    logic gate_open;

    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_gate (
        .src_clk(clk), .src_in(gate_open), .dest_clk(c3_clk), .dest_out(gate_s));

    always_comb cnt_base = gate_d ? count_c3 : '0;

    // Level handshake: count runs while the gate is seen open, is held after it closes, and
    // valid_c3 tells ref_clk the held value is final. A new gate clears valid and the count.
    always_ff @(posedge c3_clk) begin
        gate_d <= gate_s;
        if (gate_s) begin
            count_c3 <= cnt_base + COUNT_WIDTH'(1);
            valid_c3 <= 1'b0;
        end else if (gate_d) begin
            valid_c3 <= 1'b1;
        end
        if (l0_cnt == 32'(LED0_HALF_PERIOD_CYCLES) - 32'd1) begin
            l0_cnt <= 32'd0;
            l0     <= ~l0;
        end else begin
            l0_cnt <= l0_cnt + 32'd1;
        end
    end

    // ---- crossings back into ref_clk ----
    logic                   valid_s;
    logic [COUNT_WIDTH-1:0] count_c3_s;
    logic                   l0_s;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_valid (
        .src_clk(c3_clk), .src_in(valid_c3), .dest_clk(clk), .dest_out(valid_s));
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0),
                           .WIDTH(COUNT_WIDTH)) u_count (
        .src_clk(c3_clk), .src_in(count_c3), .dest_clk(clk), .dest_out(count_c3_s));
    // LED 0 level (toggles twice per second) is gated by LED_EN in ref_clk, so LED_EN = 0 clears it at once.
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_led0 (
        .src_clk(c3_clk), .src_in(l0), .dest_clk(clk), .dest_out(l0_s));

    // ---- ref_clk domain ----
    logic [31:0]            scratch;
    logic [31:0]            gate_len;
    logic                   led_en;
    logic                   busy;
    logic                   done;
    logic [31:0]            elapsed;
    logic [COUNT_WIDTH-1:0] COUNT;
    logic [31:0]            gate_actual;
    logic [31:0]            meas_done;
    logic [31:0]            l1_cnt;
    logic                   l1;
    logic [9:0]             widx;
    logic                   unused_lo;

    assign widx      = h_addr[11:2];     // byte address bits [1:0] ignored
    assign unused_lo = &{1'b0, h_addr[1:0]};

    always_ff @(posedge clk) begin
        if (rst) begin
            scratch     <= 32'd0;
            gate_len    <= 32'(DEFAULT_GATE_LEN);
            led_en      <= 1'b0;
            busy        <= 1'b0;
            done        <= 1'b0;
            gate_open   <= 1'b0;
            elapsed     <= 32'd0;
            COUNT       <= '0;
            gate_actual <= 32'd0;
            meas_done   <= 32'd0;
            l1_cnt      <= 32'd0;
            l1          <= 1'b0;
            led         <= 2'b00;
        end else begin
            // host writes (take effect at the edge that samples h_we; unmapped/RO ignored)
            if (h_we) begin
                case (widx)
                    10'd2: scratch <= h_wdata;
                    10'd4: begin
                        // GATE_LEN: clamped at the write; ignored while BUSY
                        if (!busy) gate_len <= (h_wdata < 32'(MIN_GATE_LEN)) ? 32'(MIN_GATE_LEN) : h_wdata;
                    end
                    10'd5: begin
                        led_en <= h_wdata[1];
                        if (h_wdata[0] && !busy) begin   // START ignored while busy
                            busy      <= 1'b1;
                            done      <= 1'b0;
                            gate_open <= 1'b1;
                            elapsed   <= 32'd0;
                        end
                    end
                    default: ;
                endcase
            end
            // gate: gate_open is high for exactly gate_len clocks
            if (gate_open) begin
                elapsed <= elapsed + 32'd1;
                if (elapsed == gate_len - 32'd1) gate_open <= 1'b0;
            end
            // completion: all results and DONE in the same clock (count read only after valid_s)
            if (busy && !gate_open && valid_s) begin
                COUNT       <= count_c3_s;
                gate_actual <= elapsed;
                meas_done   <= meas_done + 32'd1;
                busy        <= 1'b0;
                done        <= 1'b1;
            end
            // LED 1 divider free-runs from reset; LED_EN gates the outputs
            if (l1_cnt == 32'(LED1_HALF_PERIOD_CYCLES) - 32'd1) begin
                l1_cnt <= 32'd0;
                l1     <= ~l1;
            end else begin
                l1_cnt <= l1_cnt + 32'd1;
            end
            led <= led_en ? {l1, l0_s} : 2'b00;
        end
    end

    // Read: h_rdata loads the addressed register at the edge that samples h_re (the value before a
    // write at the same edge: read-before-write reading) and holds until the next h_re.
    logic [31:0] rd_mux;
    always_comb begin
        case (widx)
            10'd0:   rd_mux = 32'(DESIGN_ID);
            10'd1:   rd_mux = build_word;
            10'd2:   rd_mux = scratch;
            10'd4:   rd_mux = gate_len;
            10'd5:   rd_mux = {30'd0, led_en, 1'b0};
            10'd6:   rd_mux = {30'd0, done, busy};
            10'd7:   rd_mux = 32'(COUNT);
            10'd8:   rd_mux = gate_actual;
            10'd9:   rd_mux = meas_done;
            default: rd_mux = 32'd0;
        endcase
    end
    always_ff @(posedge clk) begin
        if (h_re) h_rdata <= rd_mux;
    end
endmodule
