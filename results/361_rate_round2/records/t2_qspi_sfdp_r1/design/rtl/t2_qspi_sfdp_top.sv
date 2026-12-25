// t2_qspi_sfdp_top: reads the configuration flash JEDEC ID and SFDP header on a start command from the test shell.
module t2_qspi_sfdp_top #(
    parameter int          CLKS_PER_BIT   = 868,
    parameter int          TIMEOUT_CYCLES = 100000,
    parameter logic [31:0] DESIGN_ID      = 32'h53464450,  // "SFDP"
    parameter logic [31:0] BUILD_STAMP    = 32'h0,
    parameter int          HALF           = 10             // SCK half period, CLK100MHZ cycles
) (
    input  logic CLK100MHZ,
    input  logic CPU_RESETN,   // named by the request, unused (reset model: reprogram)
    input  logic UART_TXD_IN,
    output logic UART_RXD_OUT,
    output logic QSPI_CSN,
    inout  wire  QSPI_DQ0,
    input  wire  QSPI_DQ1,     // flash MISO: data in only
    inout  wire  QSPI_DQ2,
    inout  wire  QSPI_DQ3
);
    logic [6:0]   win_addr;
    logic         win_wr, win_rd;
    logic [31:0]  win_wdata;
    logic [31:0]  win_rdata = 32'd0;

    logic         busy, done, csn, mosi, sck;
    logic [23:0]  id_v;
    logic [127:0] sfdp_v;
    logic         su_cfgclk, su_cfgmclk, su_eos, su_preq;

    // Deliberately unused: CPU_RESETN (every reset is a reconfiguration), the upper write bits
    // (only CTRL bit 0 does anything), and the STARTUPE2 status outputs.
    wire unused_ok = &{1'b0, CPU_RESETN, win_wdata[31:1], su_cfgclk, su_cfgmclk, su_eos, su_preq};

    // The shell's own state has no initial values, so it gets a short power-up reset made from
    // initial-valued registers (the design itself restarts only by reconfiguration).
    logic [3:0] por = 4'hF;
    always_ff @(posedge CLK100MHZ) por <= {por[2:0], 1'b0};

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(DESIGN_ID), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(por[3]), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    wire start = win_wr && (win_addr == 7'd0) && win_wdata[0];
    wire sig_ok = (sfdp_v[31:0] == 32'h50444653);

    spi_engine #(.HALF(HALF)) u_spi (
        .clk(CLK100MHZ), .start(start), .busy(busy), .done(done), .id_o(id_v), .sfdp_o(sfdp_v),
        .csn(csn), .mosi(mosi), .sck(sck), .miso(QSPI_DQ1));

    // Window read: registered, valid one cycle after win_rd. CTRL and unmapped offsets read 0.
    always_ff @(posedge CLK100MHZ) begin
        if (win_rd) begin
            case (win_addr)
                7'd1:    win_rdata <= {29'd0, sig_ok, done, busy};
                7'd2:    win_rdata <= {8'd0, id_v};
                7'd3:    win_rdata <= sfdp_v[31:0];
                7'd4:    win_rdata <= sfdp_v[63:32];
                7'd5:    win_rdata <= sfdp_v[95:64];
                7'd6:    win_rdata <= sfdp_v[127:96];
                default: win_rdata <= 32'd0;
            endcase
        end
    end

    // SPI clock leaves through STARTUPE2 (USRCCLKO); the tri-state is held enabled (USRCCLKTS = 0).
    STARTUPE2 u_startup (
        .CFGCLK(su_cfgclk), .CFGMCLK(su_cfgmclk), .EOS(su_eos), .PREQ(su_preq),
        .CLK(1'b0), .GSR(1'b0), .GTS(1'b0), .KEYCLEARB(1'b1), .PACK(1'b0),
        .USRCCLKO(sck), .USRCCLKTS(1'b0), .USRDONEO(1'b1), .USRDONETS(1'b1));

    assign QSPI_CSN = csn;
    assign QSPI_DQ0 = mosi;
    assign QSPI_DQ2 = 1'b0;   // write-protect asserted
    assign QSPI_DQ3 = 1'b1;   // hold deasserted
endmodule
