// pseq_core: register window, 16 entries and playback engine of the LED pattern sequencer.
// Next-state is computed in one always_comb: a window write is applied first, then the button
// press, then one playback step (the order of model.py), so LED shows a write the next clock.
module pseq_core #(
    parameter int TICK_CYCLES = 100000
) (
    input  logic        clk,
    input  logic        rst,        // synchronous, active high
    input  logic [6:0]  win_addr,
    input  logic        win_wr,
    input  logic        win_rd,
    input  logic [23:0] win_wdata,  // bits 31:24 of the window are never used
    output logic [31:0] win_rdata,
    input  logic        press,      // debounced BTNC press pulse
    output logic [15:0] led
);
    localparam int TC = (TICK_CYCLES < 1) ? 1 : TICK_CYCLES;
    localparam int PW = $clog2(TC + 1) + 1;

    // entries: power up 0, not changed by reset
    logic [15:0] pat [16];
    logic [7:0]  dur [16];

    logic        run, paused, done, oneshot;
    logic [4:0]  length;
    logic [3:0]  index;
    logic [15:0] loops;
    logic [PW-1:0] pre;
    logic [8:0]  tick;

    logic        n_run, n_paused, n_done, n_oneshot;
    logic [4:0]  n_length;
    logic [3:0]  n_index;
    logic [15:0] n_loops;
    logic [PW-1:0] n_pre;
    logic [8:0]  n_tick;
    logic [PW-1:0] pre_inc;
    logic [8:0]  tick_inc;
    logic [8:0]  dcur;
    logic [7:0]  dur_cur;
    logic [15:0] pat_cur;
    logic [15:0] n_led;
    logic        ent_wr;
    logic [3:0]  ent_sel;

    initial begin
        for (int i = 0; i < 16; i++) begin
            pat[i] = 16'h0;
            dur[i] = 8'h0;
        end
    end

    assign ent_wr  = win_wr && (win_addr[6:4] == 3'd1);
    assign ent_sel = win_addr[3:0];

    always_comb begin
        n_run     = run;
        n_paused  = paused;
        n_done    = done;
        n_oneshot = oneshot;
        n_length  = length;
        n_index   = index;
        n_loops   = loops;
        n_pre     = pre;
        n_tick    = tick;
        pre_inc   = '0;
        tick_inc  = '0;
        dcur      = '0;

        // 1. window write
        if (win_wr && (win_addr == 7'd0)) begin
            n_oneshot = win_wdata[1];
            if (win_wdata[0]) begin
                // start, also when already running: entry 0, LOOPS and DONE cleared
                // (two readings: start also clears PAUSED; chosen as in model.py)
                n_run    = 1'b1;
                n_index  = 4'd0;
                n_loops  = 16'd0;
                n_done   = 1'b0;
                n_pre    = '0;
                n_tick   = 9'd0;
                n_paused = 1'b0;
            end else if (run) begin
                // stop keeps INDEX and LOOPS (two readings: stop also clears PAUSED, as model.py)
                n_run    = 1'b0;
                n_paused = 1'b0;
            end
        end
        if (win_wr && (win_addr == 7'd1)) begin
            if (win_wdata[4:0] != 5'd0 && win_wdata[4:0] <= 5'd16) n_length = win_wdata[4:0];
        end

        // 2. button press toggles PAUSED only while running
        if (press && n_run) n_paused = !n_paused;

        // 3. playback step
        dur_cur = dur[n_index];
        if (ent_wr && ent_sel == n_index) dur_cur = win_wdata[23:16];
        if (n_run && !n_paused) begin
            pre_inc = n_pre + 1'b1;
            n_pre   = pre_inc;
            if (pre_inc >= PW'(TC)) begin
                n_pre    = '0;
                tick_inc = n_tick + 9'd1;
                n_tick   = tick_inc;
                dcur     = (dur_cur == 8'd0) ? 9'd256 : {1'b0, dur_cur};
                if (tick_inc >= dcur) begin
                    n_tick = 9'd0;
                    if ({1'b0, n_index} >= n_length - 5'd1) begin
                        n_loops = loops + 16'd1;   // wraps 65535 -> 0
                        if (n_oneshot) begin
                            n_run    = 1'b0;
                            n_paused = 1'b0;
                            n_done   = 1'b1;
                        end else begin
                            n_index = 4'd0;
                        end
                    end else begin
                        n_index = n_index + 4'd1;
                    end
                end
            end
        end

        // LED: entry pattern while running or done, else 0
        pat_cur = pat[n_index];
        if (ent_wr && ent_sel == n_index) pat_cur = win_wdata[15:0];
        n_led = (n_run || n_done) ? pat_cur : 16'h0;
    end

    // entries: no reset
    always_ff @(posedge clk) begin
        if (ent_wr) begin
            pat[ent_sel] <= win_wdata[15:0];
            dur[ent_sel] <= win_wdata[23:16];
        end
    end

    // control state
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
            tick    <= 9'd0;
            led     <= 16'h0;
        end else begin
            run     <= n_run;
            paused  <= n_paused;
            done    <= n_done;
            oneshot <= n_oneshot;
            length  <= n_length;
            index   <= n_index;
            loops   <= n_loops;
            pre     <= n_pre;
            tick    <= n_tick;
            led     <= n_led;
        end
    end

    // registered read data, valid the clock after win_rd; unmapped offsets read 0
    always_ff @(posedge clk) begin
        if (win_rd) begin
            win_rdata <= 32'h0;
            if (win_addr == 7'd0)      win_rdata <= {30'h0, oneshot, run};
            else if (win_addr == 7'd1) win_rdata <= {27'h0, length};
            else if (win_addr == 7'd2) win_rdata <= {28'h0, index};
            else if (win_addr == 7'd3) win_rdata <= {29'h0, done, paused, run};
            else if (win_addr == 7'd4) win_rdata <= {16'h0, loops};
            else if (win_addr[6:4] == 3'd1) win_rdata <= {8'h0, dur[win_addr[3:0]], pat[win_addr[3:0]]};
        end
    end
endmodule
