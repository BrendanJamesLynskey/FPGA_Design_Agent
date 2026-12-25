// Byte FIFO 16x8 behind the test shell. Window: 0 PUSH, 1 POP, 2 HEAD, 3 LEVEL, 4 FLAGS, 5 AF_THRESH.
module t1_sync_fifo_regs_top #(
    parameter int          CLKS_PER_BIT   = 868,
    parameter int          TIMEOUT_CYCLES = 0,
    parameter logic [31:0] BUILD_STAMP    = 32'h0,
    parameter logic [31:0] DESIGN_ID      = 32'h4649464F  // "FIFO"
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT,
    output logic [15:0] LED
);
    // The shell cannot take 0 (its counter would have zero width). 0 means "no limit" in the
    // spec, so the shell gets 2**30 clocks (about 10 s), which is never reached in practice.
    localparam int SHELL_TIMEOUT = (TIMEOUT_CYCLES == 0) ? (1 << 30) : TIMEOUT_CYCLES;

    // Reset: asynchronous assert, synchronous release; inverted once to active high.
    logic rst_n_sync, rst;
    xpm_cdc_async_rst #(
        .DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)
    ) u_rst (
        .dest_arst(rst_n_sync), .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN));
    assign rst = ~rst_n_sync;

    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata;
    logic [31:0] win_rdata;
    logic [21:0] unused_wdata_hi;  // bits 31:10 of the write data: no register uses them
    assign unused_wdata_hi = win_wdata[31:10];

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(SHELL_TIMEOUT),
        .DESIGN_ID(DESIGN_ID), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    logic [7:0] mem [0:15];
    logic [3:0] wptr, rptr;
    logic [4:0] level;
    logic [4:0] af_thresh;
    logic       overflow, underflow;

    logic       full, empty;
    logic [7:0] head;
    assign full  = (level == 5'd16);
    assign empty = (level == 5'd0);
    assign head  = empty ? 8'h00 : mem[rptr];

    logic do_push, do_pop;
    assign do_push = win_wr && (win_addr == 7'd0) && !full;
    assign do_pop  = win_rd && (win_addr == 7'd1) && !empty;

    always_ff @(posedge CLK100MHZ) begin
        if (do_push) mem[wptr] <= win_wdata[7:0];
    end

    // Push and pop do not coincide (shell serialises); if they did, level nets out.
    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            wptr <= 4'd0;
            rptr <= 4'd0;
            level <= 5'd0;
            af_thresh <= 5'd12;
            overflow <= 1'b0;
            underflow <= 1'b0;
        end else begin
            if (do_push) wptr <= wptr + 4'd1;
            if (do_pop)  rptr <= rptr + 4'd1;
            if (do_push && !do_pop)      level <= level + 5'd1;
            else if (do_pop && !do_push) level <= level - 5'd1;

            if (win_wr && win_addr == 7'd5) af_thresh <= win_wdata[4:0];

            // Reading chosen: a new error event and a clear in the same clock: the event wins.
            if (win_wr && win_addr == 7'd4 && win_wdata[8]) overflow <= 1'b0;
            if (win_wr && win_addr == 7'd0 && full)         overflow <= 1'b1;
            if (win_wr && win_addr == 7'd4 && win_wdata[9]) underflow <= 1'b0;
            if (win_rd && win_addr == 7'd1 && empty)        underflow <= 1'b1;
        end
    end

    logic [31:0] flags;
    always_comb begin
        flags = 32'h0;
        flags[0] = empty;
        flags[1] = full;
        flags[2] = (level >= af_thresh);
        flags[8] = overflow;
        flags[9] = underflow;
    end

    always_ff @(posedge CLK100MHZ) begin
        if (rst) win_rdata <= 32'h0;
        else begin
            win_rdata <= 32'h0;
            if (win_rd) begin
                case (win_addr)
                    7'd1:    win_rdata <= {24'h0, head};
                    7'd2:    win_rdata <= {24'h0, head};
                    7'd3:    win_rdata <= {27'h0, level};
                    7'd4:    win_rdata <= flags;
                    7'd5:    win_rdata <= {27'h0, af_thresh};
                    default: win_rdata <= 32'h0;
                endcase
            end
        end
    end

    // LED[i] on when level > i, registered
    always_ff @(posedge CLK100MHZ) begin
        if (rst) LED <= 16'h0;
        else begin
            for (int i = 0; i < 16; i++) LED[i] <= (level > 5'(i));
        end
    end
endmodule
