// m6_wrap_igmp.sv: the igmp_join circuit of brief 296 (N_GROUPS 4, TICK_CLKS 64, UNSOL_TICKS 4, IMPL base or reg_in). Drives the library block with a
// repeating 42-byte frame (then 6 idle clocks) chosen per frame from nine constants (a general query, a group-specific query or another host's
// report, rtl/m6_igmp_rom.sv) and a group-enable register of which one bit toggles on about 1 clock in 2048, from combinational logic of
// the generator's registers (no output register between the generator and the block). Observes the block's outputs every clock into one
// signature word (fold_d) and three sub-signatures (the transmit stream; the events; the receive handshake), in errmask[127:32].
//
// Frame choice from the LFSR word at the frame's first clock: kind = bits [1:0] (0 general query, 1 group-specific query, 2 and 3 another host's
// report), group = bits [3:2]. m_axis_tready is high on 3 of 4 clocks (LFSR bits). Same ports toward m6_core as m6_wrap_arp.

module m6_wrap_igmp #(
    parameter int  NCYC = 1 << 20,
    parameter int  FAULT = 0,              // 1: seeded fault for the bench (bit 3 of the observed transmit byte inverted on every 97th clock)
    parameter      IMPL = "base"
) (
    input  logic         clk,
    input  logic         rst,
    input  logic         start,
    input  logic [31:0]  lfsr,
    output logic         fold_v,
    output logic [31:0]  fold_d,
    output logic         fin,
    output logic [23:0]  errcnt,
    output logic [127:0] errmask
);
    localparam logic [47:0] OWN_MAC = 48'h02_00_5E_00_00_65;
    localparam logic [31:0] OWN_IP  = 32'h0A00_0165;
    localparam logic [127:0] GROUPS = {32'hE001_0104, 32'hE001_0103, 32'hE001_0102, 32'hE001_0101};
    localparam int FRAME = 48, DRAIN = 128;
    localparam logic [31:0] CRC = 32'h04C11DB7;

    logic         gen, run;
    logic [24:0]  left;
    logic [5:0]   k;
    logic [3:0]   fsel;                  // frame index 0..8
    logic [3:0]   ge;                    // group enables
    logic [7:0]   drain;
    logic [3:0]   pre;                    // clocks of block reset after a start, before the first frame
    logic         brst;                   // the block's own reset: the core's, and the clocks after a start

    logic [7:0]   s_d;
    logic         s_v, s_last, mready;
    logic [7:0]   rom_b;
    m6_igmp_rom u_rom (.f(fsel), .k(k), .b(rom_b));
    assign s_d    = (k < 6'd42) ? rom_b : 8'h00;
    assign s_v    = gen && (k < 6'd42);
    assign s_last = gen && (k == 6'd41);
    assign mready = lfsr[3] | lfsr[5];

    logic        s_ready, m_v, m_last, e_q, e_r, e_l, e_s;
    logic [7:0]  m_d;
    igmp_join #(.N_GROUPS(4), .TICK_CLKS(64), .UNSOL_TICKS(4), .IMPL(IMPL)) u_blk (
        .clk(clk), .rst(rst || brst), .own_mac(OWN_MAC), .own_ip(OWN_IP), .groups(GROUPS), .group_en(ge),
        .s_axis_tdata(s_d), .s_axis_tvalid(s_v), .s_axis_tready(s_ready), .s_axis_tlast(s_last), .s_axis_tuser(1'b0),
        .m_axis_tdata(m_d), .m_axis_tvalid(m_v), .m_axis_tready(mready), .m_axis_tlast(m_last),
        .ev_query(e_q), .ev_report(e_r), .ev_leave(e_l), .ev_suppressed(e_s));

    logic [7:0]  m_d_obs;
    if (FAULT != 0) begin : g_fault
        logic [6:0] fcn;
        always_ff @(posedge clk) fcn <= (rst || fcn == 7'd96) ? 7'd0 : fcn + 7'd1;
        assign m_d_obs = (fcn == 7'd0) ? (m_d ^ 8'h08) : m_d;
    end else begin : g_nofault
        assign m_d_obs = m_d;
    end
    logic [31:0] g0, g1, g2;
    assign g0 = {16'd0, m_d_obs, 6'd0, m_last, m_v};
    assign g1 = {28'd0, e_s, e_l, e_r, e_q};
    assign g2 = {31'd0, s_ready};
    logic [31:0] sub0, sub1, sub2;
    function automatic logic [31:0] crcf(input logic [31:0] s, input logic [31:0] d);
        crcf = {s[30:0], 1'b0} ^ (s[31] ? CRC : 32'h0) ^ d;
    endfunction
    assign errcnt  = '0;
    assign errmask = {sub2, sub1, sub0, 32'd0};

    function automatic logic [3:0] pick(input logic [31:0] w);     // frame index from an LFSR word
        pick = (w[1:0] == 2'd0) ? 4'd0 : (w[1:0] == 2'd1) ? 4'(1 + int'(w[3:2])) : 4'(5 + int'(w[3:2]));
    endfunction

    always_ff @(posedge clk) begin
        fold_v <= 1'b0;
        if (rst) begin
            gen <= 1'b0; run <= 1'b0; fin <= 1'b0; left <= '0; k <= '0; fsel <= '0; ge <= 4'b0011; drain <= '0; pre <= '0; brst <= 1'b0;
            sub0 <= 32'hFFFF_FFFF; sub1 <= 32'hFFFF_FFFF; sub2 <= 32'hFFFF_FFFF; fold_d <= '0;
        end else if (start) begin
            gen <= 1'b0; run <= 1'b0; fin <= 1'b0; left <= 25'(NCYC); k <= '0; drain <= 8'(DRAIN); ge <= 4'b0011; pre <= 4'd8; brst <= 1'b1;
            sub0 <= 32'hFFFF_FFFF; sub1 <= 32'hFFFF_FFFF; sub2 <= 32'hFFFF_FFFF;
        end else if (pre != 4'd0) begin                // the block is held in reset for 8 clocks, then the first frame starts
            pre <= pre - 4'd1;
            if (pre == 4'd1) begin brst <= 1'b0; gen <= 1'b1; run <= 1'b1; fsel <= pick(lfsr); end
        end else begin
            if (gen) begin
                left <= left - 25'd1;
                if (left == 25'd1) gen <= 1'b0;
                if (k == 6'(FRAME - 1)) begin k <= '0; fsel <= pick(lfsr); end
                else k <= k + 6'd1;
                if (lfsr[22:12] == 11'h7FF) ge[lfsr[24:23]] <= ~ge[lfsr[24:23]];
            end else if (run) begin
                if (drain == 8'd1) begin run <= 1'b0; fin <= 1'b1; end
                drain <= drain - 8'd1;
            end
            if (run) begin
                fold_v <= 1'b1;
                fold_d <= g0 ^ {g1[15:0], g1[31:16]} ^ {g2[7:0], 24'd0};
                sub0 <= crcf(sub0, g0);
                sub1 <= crcf(sub1, g1);
                sub2 <= crcf(sub2, g2);
            end
        end
    end
endmodule
