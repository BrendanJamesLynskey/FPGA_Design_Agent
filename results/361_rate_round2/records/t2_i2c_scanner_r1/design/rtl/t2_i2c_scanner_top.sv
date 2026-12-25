// Board top: I2C bus scanner on the temperature-sensor bus, controlled via the test shell.
module t2_i2c_scanner_top #(
    parameter int          CLKS_PER_BIT   = 868,
    parameter int          TIMEOUT_CYCLES = 100_000,
    parameter logic [31:0] BUILD_STAMP    = 32'h0,
    parameter int          QUARTER        = 250   // quarter SCL period in clocks (design's own limit)
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    inout  wire         TMP_SCL,
    inout  wire         TMP_SDA,
    output logic [15:0] LED,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT
);
    // DESIGN_ID: REQ-10 gives both the text "SCAN" and the value 0x53434E41; as bytes MSB
    // first that value reads "SCNA". Reading chosen: the explicit constant 0x53434E41
    // (REQ-10 value; the bench checks this value).
    localparam logic [31:0] SCAN_ID = 32'h53434E41;

    // Reset: asserts asynchronously, releases synchronously; active high inside.
    logic rst_n_s, rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst (
        .dest_arst(rst_n_s), .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN));
    assign rst = ~rst_n_s;

`ifndef SYNTHESIS
    // Board pull-ups, simulation model only (the board provides them in hardware)
    pullup (TMP_SCL);
    pullup (TMP_SDA);
`endif

    logic scl_low, sda_low;

    // Pin levels as the design sees them: while the design drives a line low the line is
    // low by definition (wired-AND), so the pad value is only read while released.
    logic scl_pin, sda_pin;
    assign scl_pin = scl_low ? 1'b0 : TMP_SCL;
    assign sda_pin = sda_low ? 1'b0 : TMP_SDA;

    // Input synchronisers
    logic scl_in, sda_in, uart_rx_s;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SRC_INPUT_REG(0)) u_sync_scl (
        .src_clk(1'b0), .src_in(scl_pin), .dest_clk(CLK100MHZ), .dest_out(scl_in));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SRC_INPUT_REG(0)) u_sync_sda (
        .src_clk(1'b0), .src_in(sda_pin), .dest_clk(CLK100MHZ), .dest_out(sda_in));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SRC_INPUT_REG(0)) u_sync_rx (
        .src_clk(1'b0), .src_in(UART_TXD_IN), .dest_clk(CLK100MHZ), .dest_out(uart_rx_s));

    // Shell window
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(SCAN_ID), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(uart_rx_s), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    // Scanner core
    logic         busy, done, start;
    logic [7:0]   count, lowest;
    logic [127:0] map;

    // Only bit 0 of the written value matters (write 1 to start); the upper bits are
    // deliberately ignored, named "unused" so lint accepts the sink.
    logic unused_wdata_hi;
    assign unused_wdata_hi = &{1'b0, win_wdata[31:1]};
    assign start = win_wr && (win_addr == 7'h00) && win_wdata[0];

    i2c_scan_core #(.QUARTER(QUARTER)) u_core (
        .clk(CLK100MHZ), .rst(rst), .start(start), .scl_in(scl_in), .sda_in(sda_in),
        .scl_low(scl_low), .sda_low(sda_low), .busy(busy), .done(done),
        .count(count), .lowest(lowest), .map(map));

    // Open-drain pads: drive 0 or release, never drive 1
    assign TMP_SCL = scl_low ? 1'b0 : 1'bz;
    assign TMP_SDA = sda_low ? 1'b0 : 1'bz;

    assign LED = {8'b0, count};

    // Registered read, valid the cycle after win_rd; unmapped offsets read 0
    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            win_rdata <= 32'd0;
        end else if (win_rd) begin
            case (win_addr)
                7'd1:    win_rdata <= {30'd0, done, busy};
                7'd2:    win_rdata <= {24'd0, count};
                7'd3:    win_rdata <= {24'd0, lowest};
                7'd4:    win_rdata <= map[31:0];
                7'd5:    win_rdata <= map[63:32];
                7'd6:    win_rdata <= map[95:64];
                7'd7:    win_rdata <= map[127:96];
                default: win_rdata <= 32'd0;
            endcase
        end
    end
endmodule
