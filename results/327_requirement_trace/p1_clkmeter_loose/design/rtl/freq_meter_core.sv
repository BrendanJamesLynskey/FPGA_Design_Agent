// Register core of the clk_ref / clk_c3 frequency meter. Register port in the clk (clk_ref) domain.
// Readings chosen where the spec is open:
//  * clk_c3 is counted after a two-flop synchroniser and edge detect in clk_ref; LED 0 counts the same
//    synchronised edges (no clk_c3-domain logic), so it needs no second crossing.
//  * The gate closes in the clock where the gate counter reaches GATE_LEN-1; an edge seen in that
//    same clock is included in COUNT.
//  * h_rdata is loaded at the clock that samples h_re and then holds.
module freq_meter_core #(
    parameter logic [31:0] DESIGN_ID                  = 32'd546373633,
    parameter logic [31:0] GATE_LEN_DEFAULT           = 32'd156250000,
    parameter logic [31:0] GATE_LEN_MIN               = 32'd1000,
    parameter int          LED_REF_HALF_PERIOD_CYCLES = 78125000,
    parameter int          LED_C3_HALF_PERIOD_CYCLES  = 12500000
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

    // BUILD word
    logic [31:0] build_data;
    logic        build_valid;
    logic        unused_cfgclk;
    logic [31:0] build_q = 32'd0;
    USR_ACCESSE2 u_usr (.CFGCLK(unused_cfgclk), .DATA(build_data), .DATAVALID(build_valid));
    always_ff @(posedge clk) if (build_valid) build_q <= build_data;

    // clk_c3 into clk_ref
    logic c3_s, c3_d;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_c3_sync (
        .src_clk(clk_c3), .src_in(clk_c3), .dest_clk(clk), .dest_out(c3_s));
    always_ff @(posedge clk) c3_d <= c3_s;
    logic c3_edge;
    assign c3_edge = c3_s & ~c3_d;

    logic [31:0] scratch, gate_len, count, actual, meas_done, edges, gcnt;
    logic        led_en, busy, done;

    logic gate_last;
    assign gate_last = (gcnt == (gate_len - 32'd1));

    always_ff @(posedge clk) begin
        if (rst) begin
            scratch   <= 32'd0;
            gate_len  <= GATE_LEN_DEFAULT;
            led_en    <= 1'b0;
            busy      <= 1'b0;
            done      <= 1'b0;
            count     <= 32'd0;
            actual    <= 32'd0;
            meas_done <= 32'd0;
        end else begin
            if (h_we) begin
                case (h_addr)
                    12'h008: scratch <= h_wdata;
                    12'h010: if (!busy) gate_len <= (h_wdata < GATE_LEN_MIN) ? GATE_LEN_MIN : h_wdata;
                    12'h014: begin
                        led_en <= h_wdata[1];
                        if (h_wdata[0] && !busy) begin
                            busy <= 1'b1;
                            done <= 1'b0;
                        end
                    end
                    default: ;
                endcase
            end
            if (busy && gate_last) begin
                busy      <= 1'b0;
                done      <= 1'b1;
                count     <= edges + {31'd0, c3_edge};
                actual    <= gate_len;
                meas_done <= meas_done + 32'd1;
            end
        end
    end

    // gate and edge counters (datapath, no reset; cleared at START)
    always_ff @(posedge clk) begin
        if (h_we && h_addr == 12'h014 && h_wdata[0] && !busy) begin
            gcnt  <= 32'd0;
            edges <= 32'd0;
        end else if (busy) begin
            gcnt <= gcnt + 32'd1;
            if (c3_edge) edges <= edges + 32'd1;
        end
    end

    // LED blinkers
    logic [31:0] led0_cnt, led1_cnt;
    logic        led0, led1;
    always_ff @(posedge clk) begin
        if (rst) begin
            led0_cnt <= 32'd0;
            led1_cnt <= 32'd0;
            led0     <= 1'b0;
            led1     <= 1'b0;
            led      <= 2'b00;
        end else begin
            if (c3_edge) begin
                if (led0_cnt == 32'(LED_C3_HALF_PERIOD_CYCLES - 1)) begin
                    led0_cnt <= 32'd0;
                    led0     <= ~led0;
                end else led0_cnt <= led0_cnt + 32'd1;
            end
            if (led1_cnt == 32'(LED_REF_HALF_PERIOD_CYCLES - 1)) begin
                led1_cnt <= 32'd0;
                led1     <= ~led1;
            end else led1_cnt <= led1_cnt + 32'd1;
            led <= led_en ? {led1, led0} : 2'b00;
        end
    end

    // read mux
    logic [31:0] rmux;
    always_comb begin
        case (h_addr)
            12'h000: rmux = DESIGN_ID;
            12'h004: rmux = build_q;
            12'h008: rmux = scratch;
            12'h010: rmux = gate_len;
            12'h014: rmux = {30'd0, led_en, 1'b0};
            12'h018: rmux = {30'd0, done, busy};
            12'h01C: rmux = count;
            12'h020: rmux = actual;
            12'h024: rmux = meas_done;
            default: rmux = 32'd0;
        endcase
    end
    always_ff @(posedge clk) begin
        if (rst) h_rdata <= 32'd0;
        else if (h_re) h_rdata <= rmux;
    end
endmodule
