module t1_debounce_bank_top #(
    parameter int          CLKS_PER_BIT    = 868,
    parameter int          TIMEOUT_CYCLES  = 1000000,
    parameter logic [31:0] BUILD_STAMP     = 32'h0,
    parameter int          DEBOUNCE_CYCLES = 2000000
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    input  logic [15:0] SW,
    input  logic        BTNC,
    output logic [15:0] LED,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT
);
    localparam int N = 16;

    // SW[0] is unused (input 0 is BTNC)
    logic unused_sw0;
    assign unused_sw0 = SW[0];

    // Reset: asynchronous assert, synchronous release; active high inside.
    logic rst_n_s, rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst (
        .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN), .dest_arst(rst_n_s));
    assign rst = ~rst_n_s;

    // Input synchronisers
    logic [N-1:0] raw, sync;
    assign raw = {SW[15:1], BTNC};
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0),
                           .SRC_INPUT_REG(0), .WIDTH(N)) u_sync (
        .src_clk(1'b0), .src_in(raw), .dest_clk(CLK100MHZ), .dest_out(sync));

    // Window
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;
    logic [15:0] wd;
    logic [15:0] unused_wd_hi;
    assign {unused_wd_hi, wd} = win_wdata;

    fpga_shell #(.CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
                 .DESIGN_ID(32'h44424E4B), .BUILD_STAMP(BUILD_STAMP)) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    // Channels
    logic [N-1:0]    clean, prev;
    logic [7:0]      count [N];
    logic [N-1:0]    cnt_clr;
    logic [N-1:0]    edges, rise_en, fall_en;

    always_comb begin
        cnt_clr = '0;
        if (win_wr && win_addr[6:2] == 5'b00001) begin
            cnt_clr[{win_addr[1:0], 2'b00} +: 4] = 4'hF;
        end
    end

    for (genvar k = 0; k < N; k++) begin : g_ch
        debounce_ch #(.DEBOUNCE_CYCLES(DEBOUNCE_CYCLES), .COUNT_WIDTH(8)) u_ch (
            .clk(CLK100MHZ), .rst(rst), .din(sync[k]), .cnt_clr(cnt_clr[k]),
            .clean(clean[k]), .count(count[k]));
    end

    // The spec asks for asynchronous assertion of reset: the LEDs are forced to 0 as soon as the
    // reset synchroniser output asserts (it asserts asynchronously); the registers follow synchronously.
    assign LED = clean & {N{rst_n_s}};

    // Edge flags: detected one clock after the clean level changes.
    logic [N-1:0] rise_p, fall_p, set_ev, clr_ev;
    assign rise_p = clean & ~prev;
    assign fall_p = ~clean & prev;
    assign set_ev = (rise_p & rise_en) | (fall_p & fall_en);
    assign clr_ev = (win_wr && win_addr == 7'd1) ? wd : 16'h0;

    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            prev    <= '0;
            edges   <= '0;
            rise_en <= '1;
            fall_en <= '0;
        end else begin
            prev  <= clean;
            // a set event in the same clock as a clear wins
            edges <= (edges & ~clr_ev) | set_ev;
            if (win_wr && win_addr == 7'd2) rise_en <= wd;
            if (win_wr && win_addr == 7'd3) fall_en <= wd;
        end
    end

    // Read mux, registered: data valid one cycle after win_rd
    logic [31:0] rd_mux;
    always_comb begin
        rd_mux = 32'h0;
        case (win_addr)
            7'd0: rd_mux = {16'h0, clean};
            7'd1: rd_mux = {16'h0, edges};
            7'd2: rd_mux = {16'h0, rise_en};
            7'd3: rd_mux = {16'h0, fall_en};
            7'd4: rd_mux = {count[3],  count[2],  count[1],  count[0]};
            7'd5: rd_mux = {count[7],  count[6],  count[5],  count[4]};
            7'd6: rd_mux = {count[11], count[10], count[9],  count[8]};
            7'd7: rd_mux = {count[15], count[14], count[13], count[12]};
            default: rd_mux = 32'h0;
        endcase
    end

    always_ff @(posedge CLK100MHZ) begin
        if (rst)         win_rdata <= '0;
        else if (win_rd) win_rdata <= rd_mux;
    end
endmodule
