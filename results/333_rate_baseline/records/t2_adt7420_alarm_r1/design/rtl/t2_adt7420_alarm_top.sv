// t2_adt7420_alarm_top: ADT7420 temperature alarm. Test shell window registers, I2C master, alarm LED.
module t2_adt7420_alarm_top #(
    parameter int          CLKS_PER_BIT   = 868,
    parameter int          TIMEOUT_CYCLES = 100000,
    parameter logic [31:0] BUILD_STAMP    = 32'h0,
    parameter int          QUARTER        = 250,
    parameter int          PERIOD_CYCLES  = 25000000
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    inout  wire         TMP_SCL,
    inout  wire         TMP_SDA,
    input  logic        TMP_INT,
    output logic [15:0] LED,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT
);
    // ---- reset: asserts at once, releases on the clock; active high inside --------------------
    logic rst_n_s, rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst (
        .dest_arst(rst_n_s), .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN));
    assign rst = ~rst_n_s;

    // ---- input synchronisers ----------------------------------------------------------------
    logic int_s, scl_s, sda_s;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_sync_int (
        .src_clk(1'b0), .src_in(TMP_INT), .dest_clk(CLK100MHZ), .dest_out(int_s));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_sync_scl (
        .src_clk(1'b0), .src_in(TMP_SCL), .dest_clk(CLK100MHZ), .dest_out(scl_s));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_sync_sda (
        .src_clk(1'b0), .src_in(TMP_SDA), .dest_clk(CLK100MHZ), .dest_out(sda_s));

    // ---- test shell -------------------------------------------------------------------------
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;
    wire         unused_ok = &{1'b0, win_wdata[31:16]};

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h54414C4D), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    // ---- I2C master / sequencer -------------------------------------------------------------
    logic        scl_low, sda_low, busy, rd_active, configured, nack, rd_valid;
    logic [15:0] rd_data;
    logic [15:0] thigh, tlow;
    logic        cfg_go;

    assign cfg_go = win_wr && (win_addr == 7'd0) && win_wdata[0] && !busy;

    adt_i2c #(.QUARTER(QUARTER), .PERIOD_CYCLES(PERIOD_CYCLES), .TIMEOUT_CYCLES(TIMEOUT_CYCLES)) u_i2c (
        .clk(CLK100MHZ), .rst(rst), .go(cfg_go), .thigh(thigh), .tlow(tlow),
        .scl_in(scl_s), .sda_in(sda_s), .scl_low(scl_low), .sda_low(sda_low),
        .busy(busy), .rd_active(rd_active), .configured(configured), .nack(nack),
        .rd_valid(rd_valid), .rd_data(rd_data));

    // open drain: the lines are only ever driven low or released; the reset gates them at once
    assign TMP_SCL = (scl_low && !rst) ? 1'b0 : 1'bz;
    assign TMP_SDA = (sda_low && !rst) ? 1'b0 : 1'bz;

    // ---- registers --------------------------------------------------------------------------
    logic        alarm, valid;
    logic [15:0] temp, tmax, tmin;
    logic [31:0] samples;

    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            alarm   <= 1'b0;
            valid   <= 1'b0;
            thigh   <= 16'h2000;
            tlow    <= 16'h0500;
            temp    <= 16'h0000;
            tmax    <= 16'h0000;
            tmin    <= 16'h0000;
            samples <= 32'h0;
        end else begin
            alarm <= ~int_s;
            if (win_wr && (win_addr == 7'd2)) thigh <= win_wdata[15:0];
            if (win_wr && (win_addr == 7'd3)) tlow  <= win_wdata[15:0];
            if (cfg_go) begin
                valid   <= 1'b0;
                tmax    <= 16'h0000;
                tmin    <= 16'h0000;
                samples <= 32'h0;
            end else if (rd_valid) begin
                temp    <= rd_data;
                valid   <= 1'b1;
                samples <= samples + 32'd1;
                if (samples == 32'h0) begin   // first reading after a configure sets both
                    tmax <= rd_data;
                    tmin <= rd_data;
                end else begin
                    if ($signed(rd_data) > $signed(tmax)) tmax <= rd_data;
                    if ($signed(rd_data) < $signed(tmin)) tmin <= rd_data;
                end
            end
        end
    end

    // STATUS BUSY: configure only (BUSY during a periodic read is unspecified; reading chosen: 0)
    wire busy_cfg = busy && !rd_active;

    always_ff @(posedge CLK100MHZ) begin
        if (win_rd) begin
            case (win_addr)
                7'd1:    win_rdata <= {27'h0, alarm, nack, valid, configured, busy_cfg};
                7'd2:    win_rdata <= {16'h0, thigh};
                7'd3:    win_rdata <= {16'h0, tlow};
                7'd4:    win_rdata <= {16'h0, temp};
                7'd5:    win_rdata <= {16'h0, tmax};
                7'd6:    win_rdata <= {16'h0, tmin};
                7'd7:    win_rdata <= samples;
                default: win_rdata <= 32'h0;
            endcase
        end
    end

    assign LED = {15'h0, alarm && !rst};
endmodule
