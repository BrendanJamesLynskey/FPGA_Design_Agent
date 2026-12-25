// t2_adt7420_alarm_top: temperature alarm with the on-board ADT7420 (I2C address 0x4B).
// One clock domain (CLK100MHZ). CPU_RESETN is asynchronous and active low: xpm_cdc_async_rst asserts it
// at once and releases it on the clock; the result is inverted once into the active-high reset rst.
// TMP_SCL and TMP_SDA are driven low or released, never driven high. rst asserts at once (asynchronous
// assert inside the synchroniser), and the tri-state enable is OR-ed with rst, so both lines are released
// at once when the button is pressed (reading chosen: spec says reset "asserts at once ... releases both lines").
module t2_adt7420_alarm_top #(
    parameter int          CLKS_PER_BIT   = 868,
    // spec.yaml lists 0 ("no limit") but the shell cannot elaborate a zero timeout (zero-width counter);
    // the shell's own default is used, it only sets the serial link and never the design's behaviour.
    parameter int          TIMEOUT_CYCLES = 100000,
    parameter logic [31:0] BUILD_STAMP    = 32'h0,
    parameter logic [31:0] DESIGN_ID      = 32'h54414C4D,   // "TALM"
    parameter int          QUARTER        = 250,            // SCL period = 4 x QUARTER clocks
    parameter int          PERIOD_CYCLES  = 100000000       // clocks between temperature readings
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT,
    inout  wire         TMP_SCL,
    inout  wire         TMP_SDA,
    input  logic        TMP_INT,
    output logic [15:0] LED
);
    // ---------------------------------------------------------------- reset
    logic rst_n_s;
    logic rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst_sync (
        .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN), .dest_arst(rst_n_s));
    assign rst = !rst_n_s;

    // ---------------------------------------------------------------- alarm (TMP_INT is active low)
    logic int_s;
    logic alarm;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_int_sync (
        .src_clk(1'b0), .src_in(TMP_INT), .dest_clk(CLK100MHZ), .dest_out(int_s));
    assign alarm = !int_s;
    assign LED   = {15'd0, alarm};

    // ---------------------------------------------------------------- test shell and registers
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;
    logic        uart_tx_w;

    fpga_shell #(
        .CLKS_PER_BIT   (CLKS_PER_BIT),
        .TIMEOUT_CYCLES (TIMEOUT_CYCLES),
        .DESIGN_ID      (DESIGN_ID),
        .BUILD_STAMP    (BUILD_STAMP)
    ) u_shell (
        .clk       (CLK100MHZ),
        .rst       (rst),
        .uart_rx   (UART_TXD_IN),
        .uart_tx   (uart_tx_w),
        .win_addr  (win_addr),
        .win_wr    (win_wr),
        .win_rd    (win_rd),
        .win_wdata (win_wdata),
        .win_rdata (win_rdata)
    );
    // the serial line idles high while reset is asserted (the shell's TX flop is not yet defined then)
    assign UART_RXD_OUT = uart_tx_w || rst;

    logic        cfg_req, busy, configured, valid, nack;
    logic [15:0] thigh, tlow, temp, mx, mn;
    logic [31:0] samples;

    t2_regs u_regs (
        .clk(CLK100MHZ), .rst(rst),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata),
        .cfg_req(cfg_req), .thigh(thigh), .tlow(tlow),
        .busy(busy), .configured(configured), .valid(valid), .nack(nack), .alarm(alarm),
        .temp(temp), .mx(mx), .mn(mn), .samples(samples)
    );

    // ---------------------------------------------------------------- sequencer and I2C engine
    logic        cmd_valid, cmd_ready, done, ack_ev, ack_n;
    logic [1:0]  cmd;
    logic [7:0]  cmd_data, rdata;
    logic        scl_low, sda_low;

    t2_sequencer #(.PERIOD_CYCLES(PERIOD_CYCLES)) u_seq (
        .clk(CLK100MHZ), .rst(rst),
        .cfg_req(cfg_req), .thigh(thigh), .tlow(tlow),
        .busy(busy), .configured(configured), .valid(valid), .nack(nack),
        .temp(temp), .mx(mx), .mn(mn), .samples(samples),
        .cmd_valid(cmd_valid), .cmd_ready(cmd_ready), .cmd(cmd), .cmd_data(cmd_data),
        .done(done), .rdata(rdata), .ack_ev(ack_ev), .ack_n(ack_n)
    );

    i2c_master #(.QUARTER(QUARTER)) u_i2c (
        .clk(CLK100MHZ), .rst(rst),
        .cmd_valid(cmd_valid), .cmd_ready(cmd_ready), .cmd(cmd), .cmd_data(cmd_data),
        .done(done), .rdata(rdata), .ack_ev(ack_ev), .ack_n(ack_n),
        .scl_pad(TMP_SCL), .sda_pad(TMP_SDA),
        .scl_low(scl_low), .sda_low(sda_low)
    );

    // open drain: low or released (high impedance), never driven high.
    // scl_rel_q / sda_rel_q = 1 means released (the tri-state T input of the pad buffer).
    logic scl_rel_q = 1'b1;
    logic sda_rel_q = 1'b1;
    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            scl_rel_q <= 1'b1;
            sda_rel_q <= 1'b1;
        end else begin
            scl_rel_q <= !scl_low;
            sda_rel_q <= !sda_low;
        end
    end
    assign TMP_SCL = (scl_rel_q || rst) ? 1'bz : 1'b0;
    assign TMP_SDA = (sda_rel_q || rst) ? 1'bz : 1'b0;
endmodule
