// Sixteen-switch debounce bank, board top.
module t1_debounce_bank_top #(
    parameter int          DEBOUNCE_CYCLES = 2000000,
    parameter int          CLKS_PER_BIT    = 868,
    // spec default is 0, which the shell cannot use (its timeout would never
    // count); the shell's own default is used. It sets the shell only.
    parameter int          TIMEOUT_CYCLES  = 100_000,
    parameter logic [31:0] BUILD_STAMP     = 32'h0,
    parameter logic [31:0] DESIGN_ID       = 32'h44424E4B
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    input  logic        BTNC,
    input  logic [15:0] SW,
    output logic [15:0] LED,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT
);
    // ---------------- reset: async assert, sync release; active high inside
    logic rst_n_sync;
    logic rst;
    xpm_cdc_async_rst #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)
    ) u_rst_sync (
        .dest_arst(rst_n_sync), .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN)
    );
    assign rst = ~rst_n_sync;

    // ---------------- input synchronisers (2 flops each)
    // input 0 is BTNC; SW[0] is not used
    logic [15:0] s2;
    debounce_bank u_bank (
        .clk(CLK100MHZ), .rst(rst), .raw({SW[15:1], BTNC}), .s2(s2)
    );

    // ---------------- window
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(DESIGN_ID), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata)
    );

    // bits deliberately not used: SW[0] and the upper half of the write data
    logic unused_ok;
    assign unused_ok = &{1'b0, SW[0], win_wdata[31:16]};

    // ---------------- channels
    logic [15:0] clean, rise, fall;
    logic [7:0]  count [16];
    logic [3:0]  clr_grp;
    logic [15:0] edges, rise_en, fall_en;

    always_comb begin
        clr_grp = 4'b0000;
        if (win_wr && win_addr[6:2] == 5'b00001) clr_grp[win_addr[1:0]] = 1'b1;  // 0x04..0x07
    end

    for (genvar k = 0; k < 16; k++) begin : g_ch
        debounce_ch #(.DEBOUNCE_CYCLES(DEBOUNCE_CYCLES)) u_ch (
            .clk(CLK100MHZ), .rst(rst), .s2(s2[k]), .clr_count(clr_grp[k/4]),
            .clean(clean[k]), .rise(rise[k]), .fall(fall[k]), .count(count[k])
        );
    end

    // EDGES: set wins over a same-clock clear write
    logic [15:0] set_ev, clr_ev;
    assign set_ev = (rise & rise_en) | (fall & fall_en);
    assign clr_ev = (win_wr && win_addr == 7'h01) ? win_wdata[15:0] : 16'h0;

    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            edges   <= 16'h0000;
            rise_en <= 16'hFFFF;
            fall_en <= 16'h0000;
        end else begin
            edges <= (edges & ~clr_ev) | set_ev;
            if (win_wr && win_addr == 7'h02) rise_en <= win_wdata[15:0];
            if (win_wr && win_addr == 7'h03) fall_en <= win_wdata[15:0];
        end
    end

    // LED: clean level, one clock later. The spec makes the reset asynchronous
    // on the running design, so the output is also forced low at once by the
    // reset synchroniser's output (asserted asynchronously) through a gate.
    logic [15:0] led_q;
    always_ff @(posedge CLK100MHZ) begin
        if (rst) led_q <= 16'h0000;
        else     led_q <= clean;
    end
    assign LED = led_q & {16{rst_n_sync}};

    // read data, registered; unmapped offsets read 0
    always_ff @(posedge CLK100MHZ) begin
        if (rst) win_rdata <= 32'h0;
        else if (win_rd) begin
            case (win_addr)
                7'h00:   win_rdata <= {16'h0, clean};
                7'h01:   win_rdata <= {16'h0, edges};
                7'h02:   win_rdata <= {16'h0, rise_en};
                7'h03:   win_rdata <= {16'h0, fall_en};
                7'h04:   win_rdata <= {count[3],  count[2],  count[1],  count[0]};
                7'h05:   win_rdata <= {count[7],  count[6],  count[5],  count[4]};
                7'h06:   win_rdata <= {count[11], count[10], count[9],  count[8]};
                7'h07:   win_rdata <= {count[15], count[14], count[13], count[12]};
                default: win_rdata <= 32'h0;
            endcase
        end
    end
endmodule
