// press_core: debounce, press classification, counts, LEDs and shell window registers.
// Single clock, synchronous active-high reset (rst, taken from the reset synchroniser).
module press_core #(
    parameter int DEBOUNCE_CYCLES = 1000000,
    parameter int LONG_CYCLES     = 50000000,
    parameter int TICK_CYCLES     = 100000
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        btn_s,        // button, already synchronised
    input  logic [6:0]  win_addr,
    input  logic        win_wr,
    input  logic        win_rd,
    output logic [31:0] win_rdata,
    output logic [15:0] led
);
    localparam int DW = $clog2(DEBOUNCE_CYCLES + 1);
    localparam int TW = $clog2(TICK_CYCLES + 1);

    // ---- debounce
    logic [DW-1:0] dcnt;
    logic          deb;
    logic          deb_n;
    logic          dcnt_hit;

    assign dcnt_hit = ((32'(dcnt) + 32'd1) >= 32'(DEBOUNCE_CYCLES));
    assign deb_n    = ((btn_s != deb) && dcnt_hit) ? btn_s : deb;

    always_ff @(posedge clk) begin
        if (rst) begin
            dcnt <= '0;
            deb  <= 1'b0;
        end else begin
            deb <= deb_n;
            if (btn_s != deb && !dcnt_hit) dcnt <= dcnt + 1'b1;
            else                            dcnt <= '0;
        end
    end

    // ---- hold counter, tick divider (floor(held/TICK)) while level is high
    logic [31:0]   hold;
    logic [31:0]   held;
    logic [TW-1:0] sub;
    logic [TW-1:0] sub_n;
    logic [15:0]   q;
    logic [15:0]   q_n;
    logic          tick_hit;
    logic          fall;
    logic          is_long;

    assign held     = (hold == 32'hFFFF_FFFF) ? hold : hold + 32'd1;
    assign tick_hit = ((32'(sub) + 32'd1) >= 32'(TICK_CYCLES));
    assign sub_n    = tick_hit ? '0 : sub + 1'b1;
    assign q_n      = tick_hit ? ((q == 16'hFFFF) ? q : q + 16'd1) : q;
    assign fall     = deb && !deb_n;
    assign is_long  = (held >= 32'(LONG_CYCLES));

    always_ff @(posedge clk) begin
        if (rst || !deb || fall) begin
            hold <= '0;
            sub  <= '0;
            q    <= '0;
        end else begin
            hold <= held;
            sub  <= sub_n;
            q    <= q_n;
        end
    end

    // ---- counts, LEDs, LAST
    logic [15:0] short_cnt, long_cnt, last;
    logic        last_long, led0, led1;
    logic        clr_s, clr_l;

    assign clr_s = win_wr && (win_addr == 7'd0);
    assign clr_l = win_wr && (win_addr == 7'd1);

    always_ff @(posedge clk) begin
        if (rst) begin
            short_cnt <= '0;
            long_cnt  <= '0;
            last      <= '0;
            last_long <= 1'b0;
            led0      <= 1'b0;
            led1      <= 1'b0;
        end else begin
            // a shell write wins over a same-clock increment (spec REQ-28)
            if (clr_s)                 short_cnt <= '0;
            else if (fall && !is_long) short_cnt <= short_cnt + 16'd1;
            if (clr_l)                 long_cnt <= '0;
            else if (fall && is_long)  long_cnt <= long_cnt + 16'd1;
            if (fall) begin
                last      <= q_n;
                last_long <= is_long;
                if (is_long) led1 <= !led1;
                else         led0 <= !led0;
            end
        end
    end

    // rst asserts asynchronously (reset_sync), so gating the outputs with it makes the
    // LEDs read 0 with no clock edge (REQ-24); the registers clear on the next edge.
    assign led = rst ? 16'd0 : {short_cnt[7:0], 6'd0, led1, led0};

    // ---- window read, data valid one cycle after win_rd
    always_ff @(posedge clk) begin
        if (rst) win_rdata <= 32'd0;
        else if (win_rd) begin
            case (win_addr)
                7'd0:    win_rdata <= {16'd0, short_cnt};
                7'd1:    win_rdata <= {16'd0, long_cnt};
                7'd2:    win_rdata <= {15'd0, last_long, last};
                7'd3:    win_rdata <= {29'd0, led1, led0, deb};
                default: win_rdata <= 32'd0;
            endcase
        end
    end
endmodule
