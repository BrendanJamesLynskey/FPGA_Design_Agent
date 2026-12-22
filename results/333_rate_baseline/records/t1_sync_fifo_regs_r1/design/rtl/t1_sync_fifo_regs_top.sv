module t1_sync_fifo_regs_top #(
    parameter int          CLKS_PER_BIT   = 868,
    parameter int          TIMEOUT_CYCLES = 100000,
    parameter logic [31:0] BUILD_STAMP    = 32'h0
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT,
    output logic [15:0] LED
);
    logic rst_n_s, rst, rx_s;

    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst_sync (
        .dest_arst(rst_n_s), .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN));
    assign rst = ~rst_n_s;   // the one inversion: active high inside

    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_rx_sync (
        .src_clk(1'b0), .src_in(UART_TXD_IN), .dest_clk(CLK100MHZ), .dest_out(rx_s));

    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata;
    logic [31:0] win_rdata;

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h4649464F), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(rx_s), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    logic [7:0] head;
    logic [4:0] level;
    logic       full, empty, ovf_ev, unf_ev;
    logic       push, pop;

    assign push = win_wr && (win_addr == 7'd0);
    assign pop  = win_rd && (win_addr == 7'd1);

    sync_fifo #(.DEPTH(16), .WIDTH(8)) u_fifo (
        .clk(CLK100MHZ), .rst(rst), .push(push), .push_data(win_wdata[7:0]),
        .pop(pop), .head(head), .level(level), .full(full), .empty(empty),
        .overflow(ovf_ev), .underflow(unf_ev));

    logic       ovf, unf;
    logic [4:0] af_thresh;
    logic       almost_full;
    assign almost_full = (level >= af_thresh);

    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            ovf       <= 1'b0;
            unf       <= 1'b0;
            af_thresh <= 5'd12;
        end else begin
            // clear first, event after: an event wins over a clear in the same clock
            if (win_wr && win_addr == 7'd4) begin
                if (win_wdata[8]) ovf <= 1'b0;
                if (win_wdata[9]) unf <= 1'b0;
            end
            if (ovf_ev) ovf <= 1'b1;
            if (unf_ev) unf <= 1'b1;
            if (win_wr && win_addr == 7'd5) af_thresh <= win_wdata[4:0];
        end
    end

    // upper write-data bits are not used by any register; they are ANDed with 0 into
    // the unmapped read value so every shell bit is referenced
    logic [21:0] hi_zero;
    assign hi_zero = win_wdata[31:10] & 22'd0;
    logic [2:0] mid_zero;
    assign mid_zero = win_wdata[7:5] & 3'd0;

    // read data registered: valid one cycle after win_rd
    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            win_rdata <= 32'd0;
        end else if (win_rd) begin
            case (win_addr)
                7'd1:    win_rdata <= {24'd0, head};
                7'd2:    win_rdata <= {24'd0, head};
                7'd3:    win_rdata <= {27'd0, level};
                7'd4:    win_rdata <= {hi_zero[21:0] , unf, ovf, 5'd0, almost_full, full, empty};
                7'd5:    win_rdata <= {27'd0, af_thresh};
                default: win_rdata <= {29'd0, mid_zero};
            endcase
        end
    end

    // LED[k] = LEVEL > k, registered; forced to 0 while reset is asserted (reading:
    // LEDs are dark during reset, even before the first clock edge of a short reset)
    logic [15:0] led_q;
    always_ff @(posedge CLK100MHZ) begin
        if (rst) led_q <= 16'd0;
        else begin
            for (int k = 0; k < 16; k++) led_q[k] <= (level > 5'(k));
        end
    end
    assign LED = led_q & {16{~rst}};
endmodule
