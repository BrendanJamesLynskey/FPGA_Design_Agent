// pseq_core.sv: register file and sequencer of the LED pattern sequencer.
// One clock, synchronous active-high reset. The 16 table entries are not reset.
module pseq_core #(
    parameter int TICK_CYCLES     = 100000,
    parameter int DEBOUNCE_CYCLES = 1000000
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        btn_s,        // BTNC, already synchronised
    input  logic [6:0]  win_addr,
    input  logic        win_wr,
    input  logic        win_rd,
    input  logic [23:0] win_wdata,    // bits 31:24 of the window data are not used
    output logic [31:0] win_rdata,
    output logic [15:0] led
);
    localparam int PW = (TICK_CYCLES > 1) ? $clog2(TICK_CYCLES) : 1;
    localparam int DW = $clog2(DEBOUNCE_CYCLES + 1) + 1;
    localparam logic [8:0] TK_START = (TICK_CYCLES == 1) ? 9'd1 : 9'd0;

    // table: PATTERN [15:0], DUR [23:16] per entry; power up as 0
    logic [15:0][23:0] tbl = '0;

    logic        run, paused, done, oneshot;
    logic [4:0]  length;
    logic [3:0]  index;
    logic [15:0] loops;
    logic [PW-1:0] pre;
    logic [8:0]  tk;
    logic        deb;
    logic [DW-1:0] dcnt;

    logic        run_n, paused_n, done_n, oneshot_n;
    logic [4:0]  length_n;
    logic [3:0]  index_n;
    logic [15:0] loops_n;
    logic [PW-1:0] pre_n, pre_start;
    logic [8:0]  tk_n;
    logic        deb_n;
    logic [DW-1:0] dcnt_n;

    logic [23:0] cur;
    logic [8:0]  dlim;
    logic [DW-1:0] dinc;
    logic        wr_ctrl, wr_len, wr_ent;
    logic        start;

    assign cur  = tbl[index];
    assign dlim = (cur[23:16] == 8'd0) ? 9'd256 : {1'b0, cur[23:16]};
    assign dinc = dcnt + 1'b1;

    assign wr_ctrl = win_wr && (win_addr == 7'h00);
    assign wr_len  = win_wr && (win_addr == 7'h01);
    assign wr_ent  = win_wr && (win_addr[6:4] == 3'h1);

    // pre = 1 after a step change (the model's cnt = 1), 0 when TICK_CYCLES = 1
    always_comb begin
        pre_start    = '0;
        pre_start[0] = (TICK_CYCLES != 1);
    end

    // LED: pattern of the playing entry while running or done, else 0.
    assign led = (run || done) ? cur[15:0] : 16'h0000;

    always_comb begin
        run_n     = run;
        paused_n  = paused;
        done_n    = done;
        oneshot_n = oneshot;
        length_n  = length;
        index_n   = index;
        loops_n   = loops;
        pre_n     = pre;
        tk_n      = tk;
        deb_n     = deb;
        dcnt_n    = dcnt;
        start     = 1'b0;

        // register writes first
        if (wr_ctrl) begin
            oneshot_n = win_wdata[1];
            if (win_wdata[0] && !run) begin
                // start from stopped or done: entry 0, PAUSED 0, DONE 0, LOOPS kept
                // (reading: start does not clear LOOPS, per the answered interview)
                start    = 1'b1;
                run_n    = 1'b1;
                paused_n = 1'b0;
                done_n   = 1'b0;
                index_n  = 4'd0;
                pre_n    = pre_start;
                tk_n     = TK_START;
            end else if (!win_wdata[0]) begin
                run_n    = 1'b0;
                done_n   = 1'b0;
                paused_n = 1'b0;
            end
        end
        if (wr_len && (win_wdata[4:0] >= 5'd1) && (win_wdata[4:0] <= 5'd16))
            length_n = win_wdata[4:0];

        // debounce
        if (btn_s == deb) begin
            dcnt_n = '0;
        end else begin
            dcnt_n = dinc;
            if (int'(dinc) >= DEBOUNCE_CYCLES) begin
                deb_n  = btn_s;
                dcnt_n = '0;
                if (btn_s && run_n) paused_n = !paused_n;
            end
        end

        // playback
        if (!start && run_n && !paused_n) begin
            if (tk >= dlim) begin
                pre_n = pre_start;
                tk_n  = TK_START;
                if ({1'b0, index} >= length - 5'd1) begin
                    loops_n = loops + 16'd1;
                    if (oneshot_n) begin
                        run_n  = 1'b0;
                        done_n = 1'b1;
                        pre_n  = '0;
                        tk_n   = 9'd0;
                    end else begin
                        index_n = 4'd0;
                    end
                end else begin
                    index_n = index + 4'd1;
                end
            end else if (int'(pre) == TICK_CYCLES - 1) begin
                pre_n = '0;
                tk_n  = tk + 9'd1;
            end else begin
                pre_n = pre + 1'b1;
            end
        end
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            run     <= 1'b0;
            paused  <= 1'b0;
            done    <= 1'b0;
            oneshot <= 1'b0;
            length  <= 5'd4;
            index   <= 4'd0;
            loops   <= 16'd0;
            pre     <= '0;
            tk      <= 9'd0;
            deb     <= 1'b0;
            dcnt    <= '0;
        end else begin
            run     <= run_n;
            paused  <= paused_n;
            done    <= done_n;
            oneshot <= oneshot_n;
            length  <= length_n;
            index   <= index_n;
            loops   <= loops_n;
            pre     <= pre_n;
            tk      <= tk_n;
            deb     <= deb_n;
            dcnt    <= dcnt_n;
        end
    end

    always_ff @(posedge clk) begin
        if (wr_ent) tbl[win_addr[3:0]] <= win_wdata;
    end

    // read data, valid the cycle after win_rd
    logic [23:0] rd_ent;
    assign rd_ent = tbl[win_addr[3:0]];

    always_ff @(posedge clk) begin
        if (win_rd) begin
            win_rdata <= 32'h0;
            if (win_addr[6:4] == 3'h1) begin
                win_rdata <= {8'h00, rd_ent};
            end else begin
                case (win_addr)
                    7'h00:   win_rdata <= {30'h0, oneshot, run};
                    7'h01:   win_rdata <= {27'h0, length};
                    7'h02:   win_rdata <= {28'h0, index};
                    7'h03:   win_rdata <= {29'h0, done, paused, run};
                    7'h04:   win_rdata <= {16'h0, loops};
                    default: win_rdata <= 32'h0;
                endcase
            end
        end
    end
endmodule
