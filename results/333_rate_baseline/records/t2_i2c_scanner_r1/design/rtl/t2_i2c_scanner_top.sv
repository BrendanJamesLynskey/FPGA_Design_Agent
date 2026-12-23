// Board top: I2C bus scanner on TMP_SCL/TMP_SDA with the UART test shell.
module t2_i2c_scanner_top #(
    parameter int          CLKS_PER_BIT   = 868,
    parameter int          TIMEOUT_CYCLES = 100000,
    parameter logic [31:0] BUILD_STAMP    = 32'h0,
    parameter int          QUARTER        = 250,
    parameter int          FIRST_ADDR     = 8,
    parameter int          LAST_ADDR      = 119
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    inout  wire         TMP_SCL,
    inout  wire         TMP_SDA,
    output logic [15:0] LED,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT
);
    // ---- reset: asynchronous assert, synchronous release; active high inside
    logic rst_n_s, rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst_sync (
        .dest_arst(rst_n_s), .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN));
    assign rst = !rst_n_s;

    // ---- input synchronisers (two flip-flops each)
    logic scl_s, sda_s, rx_s;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SRC_INPUT_REG(0)) u_sync_scl (
        .dest_out(scl_s), .dest_clk(CLK100MHZ), .src_clk(1'b0), .src_in(TMP_SCL));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SRC_INPUT_REG(0)) u_sync_sda (
        .dest_out(sda_s), .dest_clk(CLK100MHZ), .src_clk(1'b0), .src_in(TMP_SDA));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SRC_INPUT_REG(0)) u_sync_rx (
        .dest_out(rx_s), .dest_clk(CLK100MHZ), .src_clk(1'b0), .src_in(UART_TXD_IN));

    // ---- open-drain pads: drive low or release, never drive high
    logic scl_low, sda_low;
    assign TMP_SCL = scl_low ? 1'b0 : 1'bz;
    assign TMP_SDA = sda_low ? 1'b0 : 1'bz;

    // ---- scanner
    logic         busy, done, start;
    logic [7:0]   count, lowest;
    logic [127:0] map;

    i2c_scanner #(.QUARTER(QUARTER), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
                  .FIRST_ADDR(FIRST_ADDR), .LAST_ADDR(LAST_ADDR)) u_scan (
        .clk(CLK100MHZ), .rst(rst), .start(start), .scl_in(scl_s), .sda_in(sda_s),
        .scl_low(scl_low), .sda_low(sda_low), .busy(busy), .done(done),
        .count(count), .lowest(lowest), .map(map));

    // LED = COUNT zero-extended, same register so it changes in the same cycle
    assign LED = {8'd0, count};

    // ---- test shell and register window
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;

    fpga_shell #(.CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
                 .DESIGN_ID(32'h5343414E), .BUILD_STAMP(BUILD_STAMP)) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(rx_s), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    // CTRL (offset 0) bit 0 starts a scan; the scanner ignores it while busy.
    // Bits [31:1] of the written value are reserved and ignored (the OR term is a constant 1 that
    // marks them as deliberately read).
    logic wr_rsvd;
    assign wr_rsvd = |win_wdata[31:1];
    assign start   = win_wr && (win_addr == 7'd0) && win_wdata[0] && (wr_rsvd || !wr_rsvd);

    // read data registered: valid the cycle after win_rd; unmapped offsets read 0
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
