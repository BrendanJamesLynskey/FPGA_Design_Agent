// marquee_core: register window (CTRL LENGTH POS DIM MSG0..15), scroll counter and 7-segment scan.
// Reading chosen where the spec is open: a window write to POS in the same clock as a scroll step wins.
// Timing: the clamped length, the reduced POS and the per-digit character indexes are kept in
// registers that follow LENGTH/POS a few clocks later (far inside one 2^17-clock digit slot).
module marquee_core #(
    parameter int SCROLL_CYCLES = 25000000,
    parameter int REFRESH_BITS  = 17
) (
    input  logic        clk,
    input  logic        rst,        // synchronous, active high
    input  logic [6:0]  win_addr,
    input  logic        win_wr,
    input  logic        win_rd,
    input  logic [31:0] win_wdata,
    output logic [31:0] win_rdata,  // registered, valid the cycle after win_rd
    output logic [7:0]  seg_n,      // {DP, CG..CA}, active low
    output logic [7:0]  an_n        // active low
);
    localparam int SCW = (SCROLL_CYCLES > 1) ? $clog2(SCROLL_CYCLES) : 1;

    logic [1:0]  ctrl;
    logic [4:0]  length;
    logic [3:0]  pos;
    logic [2:0]  dim;
    logic [7:0]  msg [16];

    logic [SCW-1:0] scroll_cnt;
    logic [REFRESH_BITS+2:0] scan;

    logic [23:0] unused_wdata_hi;
    assign unused_wdata_hi = win_wdata[31:8];

    // clamped length 1..16, registered (follows LENGTH one clock later)
    logic [4:0] lenc;
    always_ff @(posedge clk) begin
        if (rst)                   lenc <= 5'd8;
        else if (length == 5'd0)   lenc <= 5'd1;
        else if (length > 5'd16)   lenc <= 5'd16;
        else                       lenc <= length;
    end

    // POS reduced modulo the clamped length, registered (datapath, no reset needed)
    logic [3:0] pos_mod;
    always_ff @(posedge clk) pos_mod <= 4'({1'b0, pos} % lenc);

    // per-digit character index chain: idx_tab[k] = (pos_mod + k) mod lenc
    logic [3:0] idx_tab [8];
    always_ff @(posedge clk) begin
        idx_tab[0] <= pos_mod;
        for (int k = 1; k < 8; k++)
            idx_tab[k] <= ({1'b0, idx_tab[k-1]} + 5'd1 >= lenc) ? 4'd0 : (idx_tab[k-1] + 4'd1);
    end

    // scroll step
    logic       step;
    logic [3:0] pos_next;
    always_comb begin
        if (ctrl[1]) pos_next = (pos_mod == 4'd0) ? 4'(lenc - 5'd1) : (pos_mod - 4'd1);
        else         pos_next = ({1'b0, pos_mod} + 5'd1 >= lenc) ? 4'd0 : (pos_mod + 4'd1);
    end
    assign step = ctrl[0] && (scroll_cnt == SCW'(SCROLL_CYCLES - 1));

    logic [3:0] wpos;
    assign wpos = 4'({1'b0, win_wdata[3:0]} % lenc);

    logic msg_sel;
    assign msg_sel = (win_addr[6:4] == 3'd1);

    always_ff @(posedge clk) begin
        if (rst) begin
            ctrl       <= 2'd0;
            length     <= 5'd8;
            pos        <= 4'd0;
            dim        <= 3'd7;
            scroll_cnt <= '0;
            for (int i = 0; i < 16; i++) msg[i] <= 8'd0;
        end else begin
            // scroll counter runs only while CTRL.SCROLL is 1
            if (!ctrl[0] || step) scroll_cnt <= '0;
            else                  scroll_cnt <= scroll_cnt + 1'b1;
            if (step) pos <= pos_next;

            if (win_wr) begin
                if (win_addr == 7'd0) ctrl   <= win_wdata[1:0];
                if (win_addr == 7'd1) length <= win_wdata[4:0];
                if (win_addr == 7'd2) pos    <= wpos;   // write wins over a scroll step
                if (win_addr == 7'd3) dim    <= win_wdata[2:0];
                if (msg_sel)          msg[win_addr[3:0]] <= win_wdata[7:0];
            end
        end
    end

    // registered read data (offsets 4..15 and 0x20..0x7F read 0)
    always_ff @(posedge clk) begin
        if (rst) win_rdata <= 32'd0;
        else if (win_rd) begin
            win_rdata <= 32'd0;
            if (win_addr == 7'd0) win_rdata <= {30'd0, ctrl};
            if (win_addr == 7'd1) win_rdata <= {27'd0, length};
            if (win_addr == 7'd2) win_rdata <= {28'd0, pos};
            if (win_addr == 7'd3) win_rdata <= {29'd0, dim};
            if (msg_sel)          win_rdata <= {24'd0, msg[win_addr[3:0]]};
        end
    end

    // display scan: stage 1 picks the character index, stage 2 reads it
    logic [2:0] digit;
    logic [2:0] off_top;
    assign digit   = scan[REFRESH_BITS+2:REFRESH_BITS];
    assign off_top = scan[REFRESH_BITS-1:REFRESH_BITS-3];

    logic [3:0] idx_r;
    logic [7:0] an_r;

    always_ff @(posedge clk) begin
        if (rst) begin
            scan   <= '0;
            idx_r  <= 4'd0;
            an_r   <= 8'hFF;
            seg_n  <= 8'hFF;
            an_n   <= 8'hFF;
        end else begin
            scan  <= scan + 1'b1;
            idx_r <= idx_tab[digit];
            // lit while the top three bits of the slot offset are <= DIM, i.e. offset < (DIM+1)*2^(RB-3)
            an_r  <= (off_top <= dim) ? ~(8'd1 << digit) : 8'hFF;
            seg_n <= ~msg[idx_r];
            an_n  <= an_r;
        end
    end
endmodule
