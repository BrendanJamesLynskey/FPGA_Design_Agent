// t2_qspi_sfdp_top: reads the configuration flash JEDEC ID and SFDP header on a start write,
// results are in the test shell window (offsets 0..6).
module t2_qspi_sfdp_top #(
    parameter int          CLKS_PER_BIT       = 868,
    parameter int          TIMEOUT_CYCLES     = 100_000_000,
    parameter logic [31:0] BUILD_STAMP        = 32'h0,
    parameter int          HALF               = 10,
    parameter int          STARTUP_SCK_CYCLES = 8,
    parameter logic [31:0] DESIGN_ID          = 32'h53464450
) (
    input  logic CLK100MHZ,
    input  logic CPU_RESETN,
    input  logic UART_TXD_IN,
    output logic UART_RXD_OUT,
    output logic QSPI_CSN,
    inout  wire  QSPI_DQ0,
    input  wire  QSPI_DQ1,
    inout  wire  QSPI_DQ2,
    inout  wire  QSPI_DQ3
);
    // ---- reset: asserts at once, releases synchronised to CLK100MHZ; active high inside
    logic rst_n_sync;
    logic rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst_sync (
        .dest_arst(rst_n_sync), .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN));
    assign rst = ~rst_n_sync;

    // ---- shell window
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata;
    logic [31:0] win_rdata;

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(DESIGN_ID), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    // ---- MISO synchroniser
    logic miso_s;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_miso_sync (
        .src_clk(CLK100MHZ), .src_in(QSPI_DQ1), .dest_clk(CLK100MHZ), .dest_out(miso_s));

    // ---- SPI engine
    logic         busy, done, csn_r, sck_r, mosi_r;
    logic [23:0]  id_r;
    logic [127:0] sfdp_r;
    logic         start;
    assign start = win_wr && (win_addr == 7'd0) && win_wdata[0];

    spi_ctrl #(.HALF(HALF), .STARTUP_SCK_CYCLES(STARTUP_SCK_CYCLES)) u_spi (
        .clk(CLK100MHZ), .rst(rst), .start(start), .miso(miso_s),
        .busy(busy), .done(done), .id(id_r), .sfdp(sfdp_r),
        .csn(csn_r), .sck(sck_r), .mosi(mosi_r));

    // CSN high and SCK low at once on reset assertion (the reset flop output gates both)
    wire usrcclko = sck_r & ~rst;
    assign QSPI_CSN = csn_r | rst;
    assign QSPI_DQ0 = mosi_r;
    assign QSPI_DQ2 = 1'b0;   // write-protect low
    assign QSPI_DQ3 = 1'b1;   // hold high

    // SCK leaves the FPGA only through STARTUPE2
    STARTUPE2 u_startup (
        .USRCCLKO(usrcclko), .USRCCLKTS(1'b0), .USRDONEO(1'b1), .USRDONETS(1'b1));

    // ---- registers: offset 0 CTRL (WO, reads 0), 1 STATUS, 2 ID, 3..6 SFDP0..3; others read 0
    wire sig_ok = done && (sfdp_r[31:0] == 32'h50444653);

    // Read data is registered: valid the cycle after win_rd. Offset 0 and the unmapped offsets read 0;
    // the AND with zero only reads the unused write-data bits (removed by synthesis).
    always_ff @(posedge CLK100MHZ) begin
        if (rst) win_rdata <= '0;
        else if (win_rd) begin
            case (win_addr)
                7'd1:    win_rdata <= {29'd0, sig_ok, done, busy};
                7'd2:    win_rdata <= {8'd0, id_r};
                7'd3:    win_rdata <= sfdp_r[31:0];
                7'd4:    win_rdata <= sfdp_r[63:32];
                7'd5:    win_rdata <= sfdp_r[95:64];
                7'd6:    win_rdata <= sfdp_r[127:96];
                default: win_rdata <= {win_wdata[31:1] & 31'd0, 1'b0};
            endcase
        end
    end
endmodule
