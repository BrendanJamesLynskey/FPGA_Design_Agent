// p1_clkmeter_core: register core of the clock frequency meter.
// clk   : 156.25 MHz reference clock, register bus and gate counter, led[1]
// clk25 : 25 MHz clock under measurement, edge counter, led[0]
// Reset model: the internal power-on reset drives rst (synchronous, active high).
module p1_clkmeter_core #(
    parameter logic [31:0] DESIGN_ID          = 32'h20910001,
    parameter logic [31:0] GATE_LEN_DEFAULT   = 32'd156250000,
    parameter logic [31:0] GATE_LEN_MIN       = 32'd1000,
    parameter logic [31:0] LED0_TOGGLE_CYCLES = 32'd12500000,
    parameter logic [31:0] LED1_TOGGLE_CYCLES = 32'd78125000,
    parameter logic        SFP_TX_DISABLE_VALUE = 1'b1
) (
    input  logic        clk,
    input  logic        clk25,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    assign sfp_tx_disable = SFP_TX_DISABLE_VALUE;

    // ---- build stamp ----
    logic        unused_cfgclk;
    logic        unused_dvalid;
    logic [31:0] usr_data;
    logic [31:0] build_q;
    USR_ACCESSE2 u_usr (.CFGCLK(unused_cfgclk), .DATA(usr_data), .DATAVALID(unused_dvalid));

    // ---- clk domain state ----
    logic [31:0] scratch;
    logic [31:0] gate_len;
    logic [31:0] lat_len;
    logic [31:0] gate_cnt;
    logic [31:0] count;
    logic [31:0] gate_actual;
    logic [31:0] meas_done;
    logic        led_en;
    logic        busy;
    logic        done;
    logic        gate_open;

    // ---- crossings ----
    logic        gate_s;      // gate_open in clk25
    logic        en_s;        // led_en in clk25
    logic        valid25;     // clk25: count held
    logic [31:0] cnt25;
    logic        valid_s;     // valid25 in clk
    logic [31:0] cnt_s;       // cnt25 in clk, read only with valid_s

    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_gate_cdc (
        .src_clk(clk), .src_in(gate_open), .dest_clk(clk25), .dest_out(gate_s));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_en_cdc (
        .src_clk(clk), .src_in(led_en), .dest_clk(clk25), .dest_out(en_s));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_valid_cdc (
        .src_clk(clk25), .src_in(valid25), .dest_clk(clk), .dest_out(valid_s));
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0), .WIDTH(32)) u_cnt_cdc (
        .src_clk(clk25), .src_in(cnt25), .dest_clk(clk), .dest_out(cnt_s));

    // ---- clk25 domain: edge counter. cnt25 holds still while the gate is closed, so it is
    //      stable whenever valid25 is 1 (quasi-static handshake). ----
    logic gate_q = 1'b0;
    logic seen   = 1'b0;
    logic [31:0] cnt25_r = 32'd0;
    logic        valid25_r = 1'b0;
    always_ff @(posedge clk25) begin
        gate_q <= gate_s;
        if (gate_s) begin
            cnt25_r   <= (gate_q ? cnt25_r : 32'd0) + 32'd1;
            valid25_r <= 1'b0;
            seen      <= 1'b1;
        end else begin
            valid25_r <= seen;
        end
    end
    assign cnt25   = cnt25_r;
    assign valid25 = valid25_r;

    // ---- clk25 domain: led[0] ----
    logic [31:0] c0   = 32'd0;
    logic        led0 = 1'b0;
    always_ff @(posedge clk25) begin
        if (!en_s) begin
            c0   <= 32'd0;
            led0 <= 1'b0;
        end else if (c0 == LED0_TOGGLE_CYCLES - 32'd1) begin
            c0   <= 32'd0;
            led0 <= ~led0;
        end else begin
            c0 <= c0 + 32'd1;
        end
    end

    // ---- clk domain: led[1] ----
    logic [31:0] c1;
    logic        led1;
    always_ff @(posedge clk) begin
        if (rst || !led_en) begin
            c1   <= 32'd0;
            led1 <= 1'b0;
        end else if (c1 == LED1_TOGGLE_CYCLES - 32'd1) begin
            c1   <= 32'd0;
            led1 <= ~led1;
        end else begin
            c1 <= c1 + 32'd1;
        end
    end
    // led[0] is also forced low by LED_EN directly so that disabling is immediate
    // (the clk25 side learns of LED_EN a few clk25 cycles later).
    assign led = {led1, led0 & led_en};

    // ---- register bus and measurement control (clk) ----
    logic        start;
    logic [31:0] gl_wr;
    assign start = h_we && (h_addr == 12'h014) && h_wdata[0] && !busy;
    assign gl_wr = (h_wdata < GATE_LEN_MIN) ? GATE_LEN_MIN : h_wdata;

    always_ff @(posedge clk) begin
        build_q <= usr_data;
        if (rst) begin
            scratch     <= 32'd0;
            gate_len    <= GATE_LEN_DEFAULT;
            lat_len     <= 32'd0;
            gate_cnt    <= 32'd0;
            count       <= 32'd0;
            gate_actual <= 32'd0;
            meas_done   <= 32'd0;
            led_en      <= 1'b0;
            busy        <= 1'b0;
            done        <= 1'b0;
            gate_open   <= 1'b0;
            h_rdata     <= 32'd0;
        end else begin
            if (h_we) begin
                case (h_addr)
                    12'h008: scratch <= h_wdata;
                    12'h010: if (!busy) gate_len <= gl_wr;   // ignored while busy
                    12'h014: led_en <= h_wdata[1];            // bit 0 START is self-clearing
                    default: ;
                endcase
            end
            if (gate_open) begin
                gate_cnt <= gate_cnt - 32'd1;
                if (gate_cnt == 32'd1) gate_open <= 1'b0;
            end
            if (start) begin
                busy      <= 1'b1;
                done      <= 1'b0;
                gate_open <= 1'b1;
                gate_cnt  <= gate_len;
                lat_len   <= gate_len;
            end else if (busy && !gate_open && valid_s) begin
                // result registers, BUSY, DONE and MEAS_DONE change in the same clock
                busy        <= 1'b0;
                done        <= 1'b1;
                count       <= cnt_s;
                gate_actual <= lat_len;
                meas_done   <= meas_done + 32'd1;
            end
            // read: the addressed register is shown the clock after h_re and held
            if (h_re) begin
                case (h_addr)
                    12'h000: h_rdata <= DESIGN_ID;
                    12'h004: h_rdata <= build_q;
                    12'h008: h_rdata <= scratch;
                    12'h010: h_rdata <= gate_len;
                    12'h014: h_rdata <= {30'd0, led_en, 1'b0};
                    12'h018: h_rdata <= {30'd0, done, busy};
                    12'h01C: h_rdata <= count;
                    12'h020: h_rdata <= gate_actual;
                    12'h024: h_rdata <= meas_done;
                    default: h_rdata <= 32'd0;
                endcase
            end
        end
    end
endmodule
