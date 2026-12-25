module t1_press_classifier_top #(
    parameter int          CLKS_PER_BIT    = 868,
    parameter int          TIMEOUT_CYCLES  = 1000000,
    parameter logic [31:0] BUILD_STAMP     = 32'h0,
    parameter int          DEBOUNCE_CYCLES = 1000000,
    parameter int          LONG_CYCLES     = 50000000,
    parameter int          TICK_CYCLES     = 100000
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    input  logic        BTNC,
    output logic [15:0] LED,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT
);
    logic rst_n_sync, rst, btn_s;

    // reset: asserts asynchronously, release synchronised; inverted once to active high
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst_sync (
        .dest_arst(rst_n_sync), .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN));
    assign rst = ~rst_n_sync;

    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_btn_sync (
        .dest_out(btn_s), .dest_clk(CLK100MHZ), .src_clk(1'b0), .src_in(BTNC));

    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] unused_win_wdata;   // any write clears; the data is not used
    logic [31:0] win_rdata;

    fpga_shell #(.CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
                 .DESIGN_ID(32'h50525343), .BUILD_STAMP(BUILD_STAMP)) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(unused_win_wdata), .win_rdata(win_rdata));

    logic        deb, last_long, led0, led1;
    logic [15:0] short_count, long_count, last;

    wire clr_short = win_wr && (win_addr == 7'd0);
    wire clr_long  = win_wr && (win_addr == 7'd1);

    press_classifier #(.DEBOUNCE_CYCLES(DEBOUNCE_CYCLES), .LONG_CYCLES(LONG_CYCLES),
                       .TICK_CYCLES(TICK_CYCLES)) u_cls (
        .clk(CLK100MHZ), .rst(rst), .btn_s(btn_s),
        .clr_short(clr_short), .clr_long(clr_long),
        .deb(deb), .short_count(short_count), .long_count(long_count),
        .last(last), .last_long(last_long), .led0(led0), .led1(led1));

    always_ff @(posedge CLK100MHZ) begin
        if (rst) win_rdata <= 32'd0;
        else if (win_rd) begin
            case (win_addr)
                7'd0:    win_rdata <= {16'd0, short_count};
                7'd1:    win_rdata <= {16'd0, long_count};
                7'd2:    win_rdata <= {15'd0, last_long, last};
                7'd3:    win_rdata <= {29'd0, led1, led0, deb};
                default: win_rdata <= 32'd0;
            endcase
        end
    end

    // LEDs drop at once when the (asynchronously asserting) reset is active, without waiting for a clock edge
    assign LED = rst ? 16'd0 : {short_count[7:0], 6'd0, led1, led0};
endmodule
