// t1_gray_stepper_top: Gray-code stepper on LED[9:0], stepped by BTNU, an automatic timer or the UART shell.
module t1_gray_stepper_top #(
    parameter int          CLKS_PER_BIT    = 868,
    parameter int          TIMEOUT_CYCLES  = 100000,
    parameter logic [31:0] BUILD_STAMP     = 32'h0,
    parameter int          DEBOUNCE_CYCLES = 1000000,
    parameter int          TICK_CYCLES     = 100000
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    input  logic        BTNU,
    input  logic [15:0] SW,
    output logic [15:0] LED,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT
);
    localparam int DW = $clog2(DEBOUNCE_CYCLES + 1);
    localparam int TW = $clog2(TICK_CYCLES + 1);

    // ---- reset: asynchronous assert, synchronous release; active high inside
    logic rst_n_s, rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst_sync (
        .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN), .dest_arst(rst_n_s));
    assign rst = ~rst_n_s;

    // ---- input synchronisers
    logic btn_s, dir_s, rx_s;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_sync_btn (
        .src_clk(1'b0), .src_in(BTNU), .dest_clk(CLK100MHZ), .dest_out(btn_s));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_sync_dir (
        .src_clk(1'b0), .src_in(SW[15]), .dest_clk(CLK100MHZ), .dest_out(dir_s));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_sync_rx (
        .src_clk(1'b0), .src_in(UART_TXD_IN), .dest_clk(CLK100MHZ), .dest_out(rx_s));

    // ---- shell
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;
    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h4752_4159), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(rx_s), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    // ---- state
    logic [9:0]    bin;
    logic          auto_en;
    logic [15:0]   rate;
    logic [15:0]   steps;
    logic [TW-1:0] tick;
    logic [15:0]   rcnt;
    logic [DW-1:0] dcnt;
    logic          dlevel, press;

    logic auto_step, btn_step, any_step;
    logic [DW-1:0] dcnt_n;
    logic          newlevel;

    assign btn_step = press;
    assign any_step = btn_step | auto_step;

    // automatic step: tick counter and rate counter
    always_comb begin
        auto_step = 1'b0;
        if (auto_en && rate != 16'd0 && tick >= TW'(TICK_CYCLES - 1) && (rcnt + 16'd1) >= rate)
            auto_step = 1'b1;
    end

    // debounce
    always_comb begin
        newlevel = dlevel;
        dcnt_n   = '0;
        if (btn_s != dlevel) begin
            dcnt_n = dcnt + DW'(1);
            if (dcnt_n >= DW'(DEBOUNCE_CYCLES)) begin
                newlevel = btn_s;
                dcnt_n   = '0;
            end
        end
    end

    logic wr_bin, wr_ctrl, wr_rate;
    assign wr_bin  = win_wr && (win_addr == 7'd1);
    assign wr_ctrl = win_wr && (win_addr == 7'd2);
    assign wr_rate = win_wr && (win_addr == 7'd3);

    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            bin     <= '0;
            auto_en <= 1'b0;
            rate    <= 16'd250;
            steps   <= '0;
            tick    <= '0;
            rcnt    <= '0;
            dcnt    <= '0;
            dlevel  <= 1'b0;
            press   <= 1'b0;
        end else begin
            // timer
            if (auto_en && rate != 16'd0) begin
                if (tick >= TW'(TICK_CYCLES - 1)) begin
                    tick <= '0;
                    rcnt <= ((rcnt + 16'd1) >= rate) ? 16'd0 : rcnt + 16'd1;
                end else begin
                    tick <= tick + TW'(1);
                end
            end else begin
                tick <= '0;
                rcnt <= '0;
            end
            // debounce / edge
            dcnt   <= dcnt_n;
            press  <= newlevel & ~dlevel;
            dlevel <= newlevel;
            // step; a coincident press and automatic step move once (steps + 1)
            if (any_step) begin
                bin   <= dir_s ? bin - 10'd1 : bin + 10'd1;
                steps <= steps + 16'd1;
            end
            // Reading chosen: a shell write to BIN in the same clock as a step wins over the step
            // (BIN takes wdata, STEPS still counts the step).
            if (wr_bin)  bin     <= win_wdata[9:0];
            if (wr_ctrl) auto_en <= win_wdata[0];
            if (wr_rate) rate    <= win_wdata[15:0];
        end
    end

    // window read data, one cycle after win_rd
    always_ff @(posedge CLK100MHZ) begin
        if (win_rd) begin
            case (win_addr)
                7'd0:    win_rdata <= {22'd0, bin ^ (bin >> 1)};
                7'd1:    win_rdata <= {22'd0, bin};
                7'd2:    win_rdata <= {23'd0, dir_s, 7'd0, auto_en};
                7'd3:    win_rdata <= {16'd0, rate};
                7'd4:    win_rdata <= {16'd0, steps};
                default: win_rdata <= 32'd0;
            endcase
        end
    end

    // Unused inputs (SW[14:0], write-data bits that no register keeps) feed a term that is always 0,
    // so LED[14:10] stay 0.
    logic sink;
    assign sink = |{SW[14:0], win_wdata[31:16], 1'b0};

    // Asynchronous assertion (REQ-21): the LEDs are forced low the moment CPU_RESETN falls, before any
    // clock edge; the registers themselves clear on the synchronised rst, held at least two clocks.
    logic [15:0] led_q;
    assign led_q = {auto_en, 4'b0, sink & 1'b0, bin ^ (bin >> 1)};
    assign LED   = led_q & {16{CPU_RESETN}};
endmodule
