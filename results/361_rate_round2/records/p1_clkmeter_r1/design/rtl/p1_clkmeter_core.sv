// p1_clkmeter_core: register core of the clock frequency meter (c3_clk measured against clk = ref_clk).
//
// Measurement: the c3_clk side counts edges free-running; its count crosses to clk as a Gray-coded
// word (xpm_cdc_gray). START latches the synchronised count, the gate runs GATE_LEN clk cycles, and
// COUNT = synchronised count at the gate end minus the one at START. Both samples see the same
// synchroniser delay, so the count is the c3_clk edges inside the gate (plus or minus one edge), and
// DONE follows the gate end within one clock. No timeout: the gate is timed by clk alone.
//
// Readings chosen (spec leaves them open):
//  - h_re and h_we in the same clock: the read returns the value before the write.
//  - LED blink counters run free; LED_EN only gates the outputs.
//  - Unaligned byte addresses (h_addr[1:0] != 0) are unmapped.
//  - BUILD: USR_ACCESS is constant after configuration; it crosses from the configuration domain
//    through a static xpm_cdc_array_single (no 0.4 ns CCLK path to clk registers).
module p1_clkmeter_core #(
    parameter int unsigned GATE_LEN_DEFAULT         = 156250000,
    parameter int unsigned GATE_LEN_MIN             = 1000,
    parameter int unsigned DESIGN_ID                = 546373633,
    parameter int unsigned LED0_HALF_PERIOD_CYCLES  = 12500000,
    parameter int unsigned LED1_HALF_PERIOD_CYCLES  = 78125000
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        c3_clk,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam logic [11:0] A_ID = 12'h000, A_BUILD = 12'h004, A_SCRATCH = 12'h008, A_GATE_LEN = 12'h010,
                            A_CTRL = 12'h014, A_STATUS = 12'h018, A_COUNT = 12'h01C, A_GATE_ACT = 12'h020,
                            A_MEAS = 12'h024;

    assign sfp_tx_disable = 1'b1;

    // ---- BUILD word: USR_ACCESS of the bitstream (static after configuration) ----
    logic [31:0] usr_data;
    logic [31:0] build_q;
    USR_ACCESSE2 u_usr (.DATA(usr_data));
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0), .WIDTH(32)) u_build_x (
        .src_clk(clk), .src_in(usr_data), .dest_clk(clk), .dest_out(build_q));

    // ---- registers ----
    logic [31:0] scratch, gate_len, gate_used, gcnt, count_q, gate_act, meas_done, start_cnt;
    logic        led_en, busy, done;

    // ---- c3_clk side and crossings ----
    logic        led_en_c3, led0_g;
    logic [31:0] edge_c3, edge_ref;

    xpm_cdc_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(1)) u_led_en_x (
        .src_clk(clk), .src_in(led_en), .dest_clk(c3_clk), .dest_out(led_en_c3));

    p1_c3_side #(.LED0_HALF_PERIOD_CYCLES(LED0_HALF_PERIOD_CYCLES)) u_c3 (
        .c3_clk(c3_clk), .led_en_c3(led_en_c3), .edge_cnt(edge_c3), .led0_g(led0_g));

    xpm_cdc_gray #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .SIM_ASSERT_CHK(0),
                   .SIM_LOSSLESS_GRAY_CHK(0), .WIDTH(32)) u_cnt_x (
        .src_clk(c3_clk), .src_in_bin(edge_c3), .dest_clk(clk), .dest_out_bin(edge_ref));

    // ---- read mux ----
    logic [31:0] rd_mux;
    always_comb begin
        case (h_addr)
            A_ID:       rd_mux = 32'(DESIGN_ID);
            A_BUILD:    rd_mux = build_q;
            A_SCRATCH:  rd_mux = scratch;
            A_GATE_LEN: rd_mux = gate_len;
            A_CTRL:     rd_mux = {30'd0, led_en, 1'b0};
            A_STATUS:   rd_mux = {30'd0, done, busy};
            A_COUNT:    rd_mux = count_q;
            A_GATE_ACT: rd_mux = gate_act;
            A_MEAS:     rd_mux = meas_done;
            default:    rd_mux = 32'd0;
        endcase
    end

    // ---- LED 1 blink (clk domain) ----
    logic [31:0] l1cnt;
    logic        l1, led1_q;

    always_ff @(posedge clk) begin
        if (rst) begin
            scratch   <= 32'd0;
            gate_len  <= 32'(GATE_LEN_DEFAULT);
            gate_used <= 32'd0;
            gcnt      <= 32'd0;
            count_q   <= 32'd0;
            gate_act  <= 32'd0;
            meas_done <= 32'd0;
            start_cnt <= 32'd0;
            led_en    <= 1'b0;
            busy      <= 1'b0;
            done      <= 1'b0;
            h_rdata   <= 32'd0;
            l1cnt     <= 32'd0;
            l1        <= 1'b0;
            led1_q    <= 1'b0;
        end else begin
            // read: samples the registers before this clock's write
            if (h_re) h_rdata <= rd_mux;

            // write
            if (h_we) begin
                case (h_addr)
                    A_SCRATCH:  scratch <= h_wdata;
                    A_GATE_LEN: if (!busy) gate_len <= (h_wdata < 32'(GATE_LEN_MIN)) ? 32'(GATE_LEN_MIN) : h_wdata;
                    A_CTRL: begin
                        led_en <= h_wdata[1];
                        if (h_wdata[0] && !busy) begin
                            busy      <= 1'b1;
                            done      <= 1'b0;
                            gcnt      <= 32'd0;
                            gate_used <= gate_len;
                            start_cnt <= edge_ref;
                        end
                    end
                    default: ;
                endcase
            end

            // gate counter and end of gate
            if (busy) begin
                if (gcnt == gate_used - 32'd1) begin
                    count_q   <= edge_ref - start_cnt;
                    gate_act  <= gate_used;
                    meas_done <= meas_done + 32'd1;
                    done      <= 1'b1;
                    busy      <= 1'b0;
                end else begin
                    gcnt <= gcnt + 32'd1;
                end
            end

            // LED 1 blink, free-running; LED_EN gates the output
            if (l1cnt == 32'(LED1_HALF_PERIOD_CYCLES - 1)) begin
                l1cnt <= 32'd0;
                l1    <= ~l1;
            end else begin
                l1cnt <= l1cnt + 32'd1;
            end
            led1_q <= l1 & led_en;
        end
    end

    // LED 0 comes from the c3_clk side (gated there by the synchronised LED_EN); the clk-domain LED_EN
    // also gates it here so that it goes off at once when LED_EN is cleared. Output gate only.
    assign led = {led1_q, led0_g & led_en};
endmodule
