// p1_clkmeter_core: register core of the clock frequency meter.
// clk (refclk, 156.25 MHz) is the bus clock and the gate ruler; clk25_c3 (25 MHz) is the measured clock.
// Reset model reprogram: control registers have a synchronous rst (held by the top's power-up counter).
// Readings chosen where the spec allows two:
//  * a GATE_LEN or START write in the clock right after a START write sees BUSY = 1 and is ignored (strict reading).
//  * a CTRL write while BUSY still updates LED_EN; only the START bit is ignored.
//  * COUNT is the difference of the synchronised c3 edge counter at gate end and at START (both delayed by the
//    same synchroniser latency), so it is within +-1 edge of the true count.
module p1_clkmeter_core #(
    parameter int unsigned DESIGN_ID = 546373633,
    parameter int unsigned GATE_LEN_DEFAULT = 156250000,
    parameter int unsigned GATE_LEN_MIN = 1000,
    parameter int unsigned LED0_HALF_PERIOD_CYCLES = 12500000,
    parameter int unsigned LED1_HALF_PERIOD_CYCLES = 78125000
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        clk25_c3,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam int W0 = (LED0_HALF_PERIOD_CYCLES > 2) ? $clog2(LED0_HALF_PERIOD_CYCLES) : 1;
    localparam int W1 = (LED1_HALF_PERIOD_CYCLES > 2) ? $clog2(LED1_HALF_PERIOD_CYCLES) : 1;
    localparam logic [31:0] GL_DEF = 32'(GATE_LEN_DEFAULT);
    localparam logic [31:0] GL_MIN = 32'(GATE_LEN_MIN);

    assign sfp_tx_disable = 1'b1;

    // ---------------- c3clk domain: free-running edge counter and LED 0 blink ----------------
    logic [31:0]   c3_cnt = 32'd0;
    logic [W0-1:0] c0_cnt = '0;
    logic          led0_r = 1'b0;
    always_ff @(posedge clk25_c3) begin
        c3_cnt <= c3_cnt + 32'd1;
        if (c0_cnt == W0'(LED0_HALF_PERIOD_CYCLES - 1)) begin
            c0_cnt <= '0;
            led0_r <= ~led0_r;
        end else begin
            c0_cnt <= c0_cnt + 1'b1;
        end
    end

    // c3clk -> refclk crossings (architecture.yaml): Gray-coded counter, two-flop; slow LED 0 level, two-flop
    logic [31:0] c3_bin;
    xpm_cdc_gray #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .REG_OUTPUT(0), .SIM_ASSERT_CHK(0),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_c3_gray (
        .src_clk(clk25_c3), .src_in_bin(c3_cnt), .dest_clk(clk), .dest_out_bin(c3_bin));
    logic led0_s;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_led0_sync (
        .src_clk(clk25_c3), .src_in(led0_r), .dest_clk(clk), .dest_out(led0_s));

    // ---------------- BUILD word ----------------
    logic        cfgclk_unused;
    logic        datavalid_unused;
    logic [31:0] build_w;
    USR_ACCESSE2 u_usr (.CFGCLK(cfgclk_unused), .DATA(build_w), .DATAVALID(datavalid_unused));
    // The USR_ACCESS word is static after configuration but sits in the CCLK domain: take it into clk
    // through a two-flop array synchroniser (static level, so per-bit skew cannot matter), then a plain register.
    logic [31:0] build_s;
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0),
                           .WIDTH(32)) u_build_sync (
        .src_clk(1'b0), .src_in(build_w), .dest_clk(clk), .dest_out(build_s));
    logic [31:0] build_q = 32'd0;
    always_ff @(posedge clk) build_q <= build_s;

    // ---------------- refclk domain ----------------
    logic [31:0] scratch;
    logic [31:0] gate_len;
    logic [31:0] count;
    logic [31:0] gate_actual;
    logic [31:0] meas_done;
    logic        led_en;
    logic        busy;
    logic        done;
    logic [31:0] ticks = 32'd0;
    logic [31:0] c3_start = 32'd0;
    logic [W1-1:0] c1_cnt = '0;
    logic          led1_r = 1'b0;

    logic [9:0]  widx;
    logic [1:0]  addr_lo_unused;     // h_addr[1:0] ignored: registers are on 4-byte steps
    logic [31:0] ticks_next;
    logic        start_req;
    logic        end_gate;
    assign widx           = h_addr[11:2];
    assign addr_lo_unused = h_addr[1:0];
    assign ticks_next     = ticks + 32'd1;
    assign start_req      = h_we && (widx == 10'd5) && h_wdata[0] && !busy;
    assign end_gate       = busy && (ticks_next == gate_len);

    // datapath without reset: gate tick counter and the c3 count at START
    always_ff @(posedge clk) begin
        if (start_req) begin
            ticks    <= 32'd0;
            c3_start <= c3_bin;
        end else if (busy) begin
            ticks <= ticks_next;
        end
    end

    // control state
    always_ff @(posedge clk) begin
        if (rst) begin
            scratch     <= 32'd0;
            gate_len    <= GL_DEF;
            led_en      <= 1'b0;
            busy        <= 1'b0;
            done        <= 1'b0;
            count       <= 32'd0;
            gate_actual <= 32'd0;
            meas_done   <= 32'd0;
        end else begin
            if (h_we) begin
                case (widx)
                    10'd2: scratch <= h_wdata;
                    10'd4: if (!busy) gate_len <= (h_wdata < GL_MIN) ? GL_MIN : h_wdata;
                    10'd5: led_en <= h_wdata[1];
                    default: ;
                endcase
            end
            if (start_req) begin
                busy <= 1'b1;
                done <= 1'b0;
            end
            if (end_gate) begin
                busy        <= 1'b0;
                done        <= 1'b1;
                count       <= c3_bin - c3_start;
                gate_actual <= ticks_next;
                meas_done   <= meas_done + 32'd1;
            end
        end
    end

    // read port: registered, holds until the next read
    logic [31:0] rdata_q = 32'd0;
    always_ff @(posedge clk) begin
        if (h_re) begin
            case (widx)
                10'd0:   rdata_q <= 32'(DESIGN_ID);
                10'd1:   rdata_q <= build_q;
                10'd2:   rdata_q <= scratch;
                10'd4:   rdata_q <= gate_len;
                10'd5:   rdata_q <= {30'd0, led_en, 1'b0};
                10'd6:   rdata_q <= {30'd0, done, busy};
                10'd7:   rdata_q <= count;
                10'd8:   rdata_q <= gate_actual;
                10'd9:   rdata_q <= meas_done;
                default: rdata_q <= 32'd0;
            endcase
        end
    end
    assign h_rdata = rdata_q;

    // LED 1 blink (refclk) and LED output register: both 0 while LED_EN = 0 and after reset
    always_ff @(posedge clk) begin
        if (c1_cnt == W1'(LED1_HALF_PERIOD_CYCLES - 1)) begin
            c1_cnt <= '0;
            led1_r <= ~led1_r;
        end else begin
            c1_cnt <= c1_cnt + 1'b1;
        end
        if (rst) begin
            led <= 2'b00;
        end else begin
            led <= led_en ? {led1_r, led0_s} : 2'b00;
        end
    end
endmodule
