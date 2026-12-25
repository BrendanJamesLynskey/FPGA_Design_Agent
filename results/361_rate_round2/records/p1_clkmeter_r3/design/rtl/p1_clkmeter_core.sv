// Register core of the clock frequency meter.
// clk (clk_ref, 156.25 MHz): register port, gate timer, measurement FSM, LED 1.
// clk_25m: edge counter and LED 0. Crossings: gate_open and led_en by xpm_cdc_single,
// edge count back by xpm_cdc_handshake.
// Readings chosen where the spec allows two: a write to a register takes effect the clock after
// h_we (registers update at the edge that samples h_we, so a read in the next clock sees it);
// h_rdata is loaded at the edge that samples h_re and holds until the next h_re.
module p1_clkmeter_core #(
    parameter logic [31:0] DESIGN_ID                  = 32'h20910001,
    parameter logic [31:0] GATE_LEN_DEFAULT           = 32'd156250000,
    parameter logic [31:0] GATE_LEN_MIN               = 32'd1000,
    parameter logic [31:0] LED_REF_HALF_PERIOD_CYCLES = 32'd78125000,
    parameter logic [31:0] LED_25M_HALF_PERIOD_CYCLES = 32'd12500000
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        clk_25m,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam logic [11:0] A_ID = 12'h000, A_BUILD = 12'h004, A_SCR = 12'h008, A_GATE = 12'h010,
                            A_CTRL = 12'h014, A_STAT = 12'h018, A_CNT = 12'h01C, A_ACT = 12'h020,
                            A_MEAS = 12'h024;
    localparam logic [31:0] LED_REF_LAST = LED_REF_HALF_PERIOD_CYCLES - 32'd1;
    localparam logic [31:0] LED_25_LAST  = LED_25M_HALF_PERIOD_CYCLES - 32'd1;

    assign sfp_tx_disable = 1'b1;

    // ---------------- build stamp ----------------
    logic [31:0] build_word;
`ifdef SYNTHESIS
    USR_ACCESSE2 u_usr_access (.CFGCLK(), .DATA(build_word), .DATAVALID());
`else
    assign build_word = 32'h0;
`endif

    // ---------------- clk_ref domain ----------------
    logic [31:0] scratch;
    logic [31:0] gate_len;
    logic        led_en;
    logic        busy;
    logic        done;
    logic [31:0] count;
    logic [31:0] actual;
    logic [31:0] meas;
    logic        gate_open;
    logic [31:0] gate_cnt  = 32'd0;
    logic [31:0] gate_used = 32'd0;
    logic [31:0] led_ref_cnt;
    logic        led1;
    logic        dest_ack = 1'b0;
    logic        dest_req;
    logic [31:0] dest_out;

    logic start;
    assign start = h_we && (h_addr == A_CTRL) && h_wdata[0] && !busy;

    always_ff @(posedge clk) begin
        dest_ack <= dest_req;
        if (rst) begin
            scratch     <= 32'd0;
            gate_len    <= GATE_LEN_DEFAULT;
            led_en      <= 1'b0;
            busy        <= 1'b0;
            done        <= 1'b0;
            count       <= 32'd0;
            actual      <= 32'd0;
            meas        <= 32'd0;
            gate_open   <= 1'b0;
            led_ref_cnt <= 32'd0;
            led1        <= 1'b0;
        end else begin
            if (h_we) begin
                case (h_addr)
                    A_SCR:  scratch <= h_wdata;
                    A_GATE: if (!busy) gate_len <= (h_wdata < GATE_LEN_MIN) ? GATE_LEN_MIN : h_wdata;
                    A_CTRL: led_en <= h_wdata[1];
                    default: ;
                endcase
            end
            // gate timer: gate_open is high for exactly gate_used clk cycles
            if (start) begin
                busy      <= 1'b1;
                done      <= 1'b0;
                gate_open <= 1'b1;
                gate_cnt  <= 32'd0;
                gate_used <= gate_len;
            end else if (gate_open) begin
                gate_cnt <= gate_cnt + 32'd1;
                if (gate_cnt == gate_used - 32'd1) gate_open <= 1'b0;
            end
            // result: the edge count arrives by handshake after the gate closed
            if (dest_req && !dest_ack && busy && !gate_open) begin
                count  <= dest_out;
                actual <= gate_cnt;
                meas   <= meas + 32'd1;
                busy   <= 1'b0;
                done   <= 1'b1;
            end
            // LED 1
            if (!led_en) begin
                led_ref_cnt <= 32'd0;
                led1        <= 1'b0;
            end else if (led_ref_cnt == LED_REF_LAST) begin
                led_ref_cnt <= 32'd0;
                led1        <= ~led1;
            end else begin
                led_ref_cnt <= led_ref_cnt + 32'd1;
            end
        end
    end

    // register read: loaded on h_re, holds until the next h_re; unmapped reads 0
    always_ff @(posedge clk) begin
        if (h_re) begin
            case (h_addr)
                A_ID:    h_rdata <= DESIGN_ID;
                A_BUILD: h_rdata <= build_word;
                A_SCR:   h_rdata <= scratch;
                A_GATE:  h_rdata <= gate_len;
                A_CTRL:  h_rdata <= {30'd0, led_en, 1'b0};
                A_STAT:  h_rdata <= {30'd0, done, busy};
                A_CNT:   h_rdata <= count;
                A_ACT:   h_rdata <= actual;
                A_MEAS:  h_rdata <= meas;
                default: h_rdata <= 32'd0;
            endcase
        end
    end

    // ---------------- crossings clk_ref -> clk_25m ----------------
    logic gate_s;
    logic led_en_s;
    xpm_cdc_single #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_gate_sync (
        .src_clk(clk), .src_in(gate_open), .dest_clk(clk_25m), .dest_out(gate_s));
    xpm_cdc_single #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_led_en_sync (
        .src_clk(clk), .src_in(led_en), .dest_clk(clk_25m), .dest_out(led_en_s));

    // ---------------- clk_25m domain (no reset: cleared by the synchronised gate) ----------------
    logic        gate_q    = 1'b0;
    logic [31:0] edge_cnt  = 32'd0;
    logic [31:0] edge_hold = 32'd0;
    logic        send      = 1'b0;
    logic        src_rcv;
    logic [31:0] led_25_cnt = 32'd0;
    logic        led0       = 1'b0;

    always_ff @(posedge clk_25m) begin
        gate_q <= gate_s;
        if (gate_s) edge_cnt <= gate_q ? edge_cnt + 32'd1 : 32'd1;
        if (!gate_s && gate_q) begin
            edge_hold <= edge_cnt;
            send      <= 1'b1;
        end else if (src_rcv) begin
            send <= 1'b0;
        end
        // LED 0
        if (!led_en_s) begin
            led_25_cnt <= 32'd0;
            led0       <= 1'b0;
        end else if (led_25_cnt == LED_25_LAST) begin
            led_25_cnt <= 32'd0;
            led0       <= ~led0;
        end else begin
            led_25_cnt <= led_25_cnt + 32'd1;
        end
    end

    // ---------------- crossing clk_25m -> clk_ref: edge count by handshake ----------------
    xpm_cdc_handshake #(.DEST_EXT_HSK(1), .DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0),
                        .SRC_SYNC_FF(4), .WIDTH(32)) u_count_hs (
        .src_clk(clk_25m), .src_in(edge_hold), .src_send(send), .src_rcv(src_rcv),
        .dest_clk(clk), .dest_out(dest_out), .dest_req(dest_req), .dest_ack(dest_ack));

    assign led = {led1, led0};
endmodule
