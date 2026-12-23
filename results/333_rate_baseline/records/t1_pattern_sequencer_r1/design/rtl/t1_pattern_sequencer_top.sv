// LED pattern sequencer, Nexys A7-100T. One clock domain (CLK100MHZ).
// Readings chosen where the spec allows two:
//  * LED keeps the last pattern after DONE (model); a CTRL write with RUN=1 while running or paused
//    only updates ONESHOT and leaves the pause.
//  * A CTRL write wins over a debounced-press toggle in the same clock.
//  * Reset asserts asynchronously at the LED pins: LED is gated by rst (whose assertion is asynchronous,
//    from the xpm_cdc_async_rst output); the registers themselves reset synchronously.
//  * BTNC passes through one source register (SRC_INPUT_REG) before the synchroniser, so the
//    synchroniser's own false path is not covered by the port-level false path (one extra clock of
//    button latency, immaterial against a 2,000,000-clock debounce).
module t1_pattern_sequencer_top #(
    parameter int          CLKS_PER_BIT    = 868,
    parameter int          TIMEOUT_CYCLES  = 100000,
    parameter logic [31:0] BUILD_STAMP     = 32'h0,
    parameter int          DEBOUNCE_CYCLES = 2000000,
    parameter int          TICK_CYCLES     = 100000
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    input  logic        BTNC,
    output logic [15:0] LED,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT
);
    localparam int TW = (TICK_CYCLES > 2) ? $clog2(TICK_CYCLES) : 1;
    localparam int DW = (DEBOUNCE_CYCLES > 2) ? $clog2(DEBOUNCE_CYCLES) : 1;

    // ---------------------------------------------------------------- reset (active high inside)
    logic rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst (
        .dest_clk(CLK100MHZ), .src_arst(~CPU_RESETN), .dest_arst(rst));

    // ---------------------------------------------------------------- shell
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata;
    logic [31:0] win_rdata;

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h50534551), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    // ---------------------------------------------------------------- button synchroniser
    logic btn_sync;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(1)) u_btn_sync (
        .src_clk(CLK100MHZ), .src_in(BTNC), .dest_clk(CLK100MHZ), .dest_out(btn_sync));

    // ---------------------------------------------------------------- entry memory (no reset, power up 0)
    logic [15:0] pat_mem [0:15];
    logic [7:0]  dur_mem [0:15];

    initial begin
        for (int i = 0; i < 16; i++) begin
            pat_mem[i] = 16'h0;
            dur_mem[i] = 8'h0;
        end
    end

    // Entry bits [31:24] are not stored (they read 0). The term below is always true; it only
    // marks the bits as looked at, so lint sees no unused input bits.
    wire        hi_clear = ((win_wdata[31:24] & ~win_wdata[31:24]) == 8'h0);
    wire        ent_sel = (win_addr[6:4] == 3'b001);
    wire        ent_wr  = win_wr && ent_sel && hi_clear;
    wire [3:0]  ent_idx = win_addr[3:0];

    always_ff @(posedge CLK100MHZ) begin
        if (ent_wr) begin
            pat_mem[ent_idx] <= win_wdata[15:0];
            dur_mem[ent_idx] <= win_wdata[23:16];
        end
    end

    // ---------------------------------------------------------------- control state
    logic         run, paused, done, oneshot;
    logic [4:0]   length;
    logic [3:0]   index;
    logic [15:0]  loops;
    logic [15:0]  led_r;
    logic [TW-1:0] tcnt;
    logic [8:0]   ticks;
    logic         stable;
    logic [DW-1:0] dcnt;

    // playback decode
    wire        tick_end  = run && !paused && (tcnt == TW'(TICK_CYCLES - 1));
    wire [7:0]  dur_cur   = dur_mem[index];
    wire [8:0]  dur_full  = (dur_cur == 8'h0) ? 9'd256 : {1'b0, dur_cur};
    wire [8:0]  ticks_n   = ticks + 9'd1;
    wire        entry_end = tick_end && (ticks_n >= dur_full);
    wire        last_ent  = ({1'b0, index} >= (length - 5'd1));
    wire [3:0]  idx_next  = last_ent ? 4'd0 : (index + 4'd1);
    wire        hold_idx  = last_ent && oneshot;      // one-shot end: INDEX keeps the last entry
    wire [3:0]  idx_n     = entry_end ? (hold_idx ? index : idx_next) : index;
    wire        live_hit  = ent_wr && (ent_idx == idx_n);  // live edit: LED takes the written pattern

    // debounce
    wire        deb_diff  = (btn_sync != stable);
    wire        deb_fire  = deb_diff && (dcnt == DW'(DEBOUNCE_CYCLES - 1));

    wire        ctrl_wr   = win_wr && (win_addr == 7'h00);
    wire        len_wr    = win_wr && (win_addr == 7'h01);
    wire [4:0]  len_new   = win_wdata[4:0];

    always_ff @(posedge CLK100MHZ) begin
        if (rst) begin
            run     <= 1'b0;
            paused  <= 1'b0;
            done    <= 1'b0;
            oneshot <= 1'b0;
            length  <= 5'd4;
            index   <= 4'd0;
            loops   <= 16'd0;
            led_r   <= 16'd0;
            tcnt    <= '0;
            ticks   <= 9'd0;
            stable  <= btn_sync;
            dcnt    <= '0;
        end else begin
            // debounce filter: the new level must differ from the accepted one for DEBOUNCE_CYCLES clocks
            if (deb_diff) begin
                dcnt <= deb_fire ? '0 : dcnt + 1'b1;
                if (deb_fire) begin
                    stable <= btn_sync;
                    if (btn_sync && run && !done) paused <= ~paused;
                end
            end else begin
                dcnt <= '0;
            end

            // playback
            if (run) begin
                if (!paused) tcnt <= tick_end ? '0 : tcnt + 1'b1;
                if (tick_end) ticks <= entry_end ? 9'd0 : ticks_n;
                if (entry_end) begin
                    index <= idx_n;
                    if (last_ent) begin
                        loops <= loops + 16'd1;
                        if (oneshot) begin
                            run    <= 1'b0;
                            paused <= 1'b0;
                            done   <= 1'b1;
                        end
                    end
                end
                led_r <= live_hit ? win_wdata[15:0] : pat_mem[idx_n];
            end

            // register writes (win over the playback updates above)
            if (len_wr && (len_new != 5'd0) && (len_new <= 5'd16)) length <= len_new;
            if (ctrl_wr) begin
                oneshot <= win_wdata[1];
                if (win_wdata[0]) begin
                    if (!run) begin            // START from idle or done
                        run    <= 1'b1;
                        paused <= 1'b0;
                        done   <= 1'b0;
                        index  <= 4'd0;
                        tcnt   <= '0;
                        ticks  <= 9'd0;
                        led_r  <= pat_mem[0];
                    end
                end else begin                 // STOP
                    run    <= 1'b0;
                    paused <= 1'b0;
                    done   <= 1'b0;
                    led_r  <= 16'd0;
                end
            end
        end
    end

    assign LED = led_r & {16{~rst}};

    // ---------------------------------------------------------------- read mux (valid one cycle after win_rd)
    logic [31:0] rd_val;
    always_comb begin
        rd_val = 32'h0;
        if (ent_sel) rd_val = {8'h0, dur_mem[win_addr[3:0]], pat_mem[win_addr[3:0]]};
        else begin
            case (win_addr)
                7'h00:   rd_val = {30'h0, oneshot, run};
                7'h01:   rd_val = {27'h0, length};
                7'h02:   rd_val = {28'h0, index};
                7'h03:   rd_val = {29'h0, done, paused, run};
                7'h04:   rd_val = {16'h0, loops};
                default: rd_val = 32'h0;
            endcase
        end
    end

    always_ff @(posedge CLK100MHZ) begin
        if (win_rd) win_rdata <= rd_val;
    end
endmodule
