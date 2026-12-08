// m6_wrap_arp.sv: the arp_responder circuit of brief 296 (CACHE_N 4, HOLDOFF 8, IMPL base or reg_in). Drives the library block with a repeating
// ARP frame (42 bytes, then 6 idle clocks), a lookup every clock and a rare flush, from combinational logic of the generator's registers (no
// output register between the generator and the block: the stand-in on the board for an upstream block's output logic, which the char flow's
// boundary budget stands for). Observes the block's outputs every clock into one signature word (fold_d) and three sub-signatures (the
// transmit stream; the lookup result; the events and handshake outputs), returned in errmask[127:32] (errmask[31:0] and errcnt are 0).
//
// Per frame, from the LFSR word at the frame's first clock: pidx (3 bits, the sender's pool address 10.0.1.pidx), a reply (1 in 8) or a request,
// the target is own_ip (3 in 4), tuser on tlast (1 in 32). The sender's hardware address changes with the frame count.
// Lookups: lk_ip is a pool address (10.0.1.p) or, 1 clock in 4, an address outside it (10.0.2.p), p from the LFSR word of the clock.
// m_axis_tready is high on 3 of 4 clocks (LFSR bits); flush 1 clock in 4096.
//
// Same ports toward m6_core as m6_wrap_igmp.

module m6_wrap_arp #(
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
    localparam logic [47:0] OWN_MAC = 48'h02_00_5E_00_00_64;
    localparam logic [31:0] OWN_IP  = 32'h0A00_0164;
    localparam int FRAME = 48, DRAIN = 128;
    localparam logic [31:0] CRC = 32'h04C11DB7;

    logic         gen, run;
    logic [24:0]  left;
    logic [5:0]   k;                      // byte index in the frame, 0..47 (42..47 idle)
    logic [7:0]   fcnt;
    logic [2:0]   pidx;
    logic         rep, me, bad;
    logic [7:0]   drain;
    logic [3:0]   pre;                    // clocks of block reset after a start, before the first frame
    logic         brst;                   // the block's own reset: the core's, and the clocks after a start

    // ---- the block's inputs, from the generator's registers
    logic [7:0]   s_d;
    logic         s_v, s_last, s_user;
    logic [31:0]  lk_ip_c;
    logic         lk_v, flush_c, mready;
    logic [47:0]  sha;
    logic [31:0]  spa, tpa;
    assign sha = {8'h02, 8'h00, 8'h5E, 8'h10, 5'd0, pidx, fcnt};
    assign spa = {8'd10, 8'd0, 8'd1, 5'd0, pidx};
    assign tpa = me ? OWN_IP : {8'd10, 8'd0, 8'd1, 5'h08, pidx};
    function automatic logic [7:0] byte_at(input logic [5:0] i, input logic r, input logic [47:0] sh, input logic [31:0] sp,
                                           input logic [31:0] tp);
        case (i)
            6'd0:  byte_at = r ? OWN_MAC[47:40] : 8'hFF;  6'd1:  byte_at = r ? OWN_MAC[39:32] : 8'hFF;  6'd2:  byte_at = r ? OWN_MAC[31:24] : 8'hFF;
            6'd3:  byte_at = r ? OWN_MAC[23:16] : 8'hFF;  6'd4:  byte_at = r ? OWN_MAC[15:8]  : 8'hFF;  6'd5:  byte_at = r ? OWN_MAC[7:0]   : 8'hFF;
            6'd6:  byte_at = sh[47:40];  6'd7:  byte_at = sh[39:32];  6'd8:  byte_at = sh[31:24];
            6'd9:  byte_at = sh[23:16];  6'd10: byte_at = sh[15:8];   6'd11: byte_at = sh[7:0];
            6'd12: byte_at = 8'h08;       6'd13: byte_at = 8'h06;       6'd14: byte_at = 8'h00;       6'd15: byte_at = 8'h01;
            6'd16: byte_at = 8'h08;       6'd17: byte_at = 8'h00;       6'd18: byte_at = 8'h06;       6'd19: byte_at = 8'h04;
            6'd20: byte_at = 8'h00;       6'd21: byte_at = r ? 8'h02 : 8'h01;
            6'd22: byte_at = sh[47:40];  6'd23: byte_at = sh[39:32];  6'd24: byte_at = sh[31:24];
            6'd25: byte_at = sh[23:16];  6'd26: byte_at = sh[15:8];   6'd27: byte_at = sh[7:0];
            6'd28: byte_at = sp[31:24];  6'd29: byte_at = sp[23:16];  6'd30: byte_at = sp[15:8];   6'd31: byte_at = sp[7:0];
            6'd32: byte_at = r ? OWN_MAC[47:40] : 8'h00;  6'd33: byte_at = r ? OWN_MAC[39:32] : 8'h00;  6'd34: byte_at = r ? OWN_MAC[31:24] : 8'h00;
            6'd35: byte_at = r ? OWN_MAC[23:16] : 8'h00;  6'd36: byte_at = r ? OWN_MAC[15:8]  : 8'h00;  6'd37: byte_at = r ? OWN_MAC[7:0]   : 8'h00;
            6'd38: byte_at = tp[31:24];  6'd39: byte_at = tp[23:16];  6'd40: byte_at = tp[15:8];   6'd41: byte_at = tp[7:0];
            default: byte_at = 8'h00;
        endcase
    endfunction
    assign s_d = byte_at(k, rep, sha, spa, tpa);
    assign s_v    = gen && (k < 6'd42);
    assign s_last = gen && (k == 6'd41);
    assign s_user = s_last && bad;
    assign lk_v   = gen;
    assign lk_ip_c = lfsr[8:7] == 2'b00 ? {8'd10, 8'd0, 8'd2, 5'd0, lfsr[6:4]} : {8'd10, 8'd0, 8'd1, 5'd0, lfsr[6:4]};
    assign flush_c = gen && (lfsr[23:12] == 12'hFFF);
    assign mready  = lfsr[3] | lfsr[5];

    // ---- the block
    logic        s_ready, m_v, m_last, lk_ready, lk_done, lk_hit;
    logic [7:0]  m_d;
    logic [47:0] lk_mac;
    logic        e_rq, e_rp, e_tp, e_tq, e_ln, e_dr, e_cf;
    arp_responder #(.CACHE_N(4), .HOLDOFF(8), .IMPL(IMPL)) u_blk (
        .clk(clk), .rst(rst || brst), .own_mac(OWN_MAC), .own_ip(OWN_IP),
        .s_axis_tdata(s_d), .s_axis_tvalid(s_v), .s_axis_tready(s_ready), .s_axis_tlast(s_last), .s_axis_tuser(s_user),
        .m_axis_tdata(m_d), .m_axis_tvalid(m_v), .m_axis_tready(mready), .m_axis_tlast(m_last),
        .lk_valid(lk_v), .lk_ip(lk_ip_c), .lk_ready(lk_ready), .lk_done(lk_done), .lk_hit(lk_hit), .lk_mac(lk_mac),
        .flush(flush_c),
        .ev_rx_request(e_rq), .ev_rx_reply(e_rp), .ev_tx_reply(e_tp), .ev_tx_request(e_tq), .ev_learn(e_ln), .ev_drop(e_dr),
        .ev_conflict(e_cf));

    // ---- observation: three groups of outputs, one word each, folded every clock
    logic [7:0]  m_d_obs;
    if (FAULT != 0) begin : g_fault
        logic [6:0] fcn;
        always_ff @(posedge clk) fcn <= (rst || fcn == 7'd96) ? 7'd0 : fcn + 7'd1;
        assign m_d_obs = (fcn == 7'd0) ? (m_d ^ 8'h08) : m_d;
    end else begin : g_nofault
        assign m_d_obs = m_d;
    end
    logic [31:0] g0, g1, g2;
    assign g0 = {16'd0, m_d_obs, 5'd0, s_ready, m_last, m_v};
    assign g1 = lk_mac[31:0] ^ {lk_mac[47:32], 14'd0, lk_hit, lk_done};
    assign g2 = {24'd0, lk_ready, e_cf, e_dr, e_ln, e_tq, e_tp, e_rp, e_rq};
    logic [31:0] sub0, sub1, sub2;
    function automatic logic [31:0] crcf(input logic [31:0] s, input logic [31:0] d);
        crcf = {s[30:0], 1'b0} ^ (s[31] ? CRC : 32'h0) ^ d;
    endfunction
    assign errcnt  = '0;
    assign errmask = {sub2, sub1, sub0, 32'd0};

    always_ff @(posedge clk) begin
        fold_v <= 1'b0;
        if (rst) begin
            gen <= 1'b0; run <= 1'b0; fin <= 1'b0; left <= '0; k <= '0; fcnt <= '0; pidx <= '0; rep <= 1'b0; me <= 1'b1; bad <= 1'b0;
            drain <= '0; pre <= '0; brst <= 1'b0; sub0 <= 32'hFFFF_FFFF; sub1 <= 32'hFFFF_FFFF; sub2 <= 32'hFFFF_FFFF; fold_d <= '0;
        end else if (start) begin
            gen <= 1'b0; run <= 1'b0; fin <= 1'b0; left <= 25'(NCYC); k <= '0; fcnt <= '0; drain <= 8'(DRAIN); pre <= 4'd8; brst <= 1'b1;
            sub0 <= 32'hFFFF_FFFF; sub1 <= 32'hFFFF_FFFF; sub2 <= 32'hFFFF_FFFF;
        end else if (pre != 4'd0) begin                // the block is held in reset for 8 clocks, then the first frame starts
            pre <= pre - 4'd1;
            if (pre == 4'd1) begin
                brst <= 1'b0; gen <= 1'b1; run <= 1'b1;
                pidx <= lfsr[2:0]; rep <= lfsr[5:3] == 3'd0; me <= lfsr[7:6] != 2'd0; bad <= lfsr[12:8] == 5'd0;
            end
        end else begin
            if (gen) begin
                left <= left - 25'd1;
                if (left == 25'd1) gen <= 1'b0;
                if (k == 6'(FRAME - 1)) begin
                    k <= '0; fcnt <= fcnt + 8'd1;
                    pidx <= lfsr[2:0]; rep <= lfsr[5:3] == 3'd0; me <= lfsr[7:6] != 2'd0; bad <= lfsr[12:8] == 5'd0;
                end else k <= k + 6'd1;
            end else if (run) begin
                if (drain == 8'd1) begin run <= 1'b0; fin <= 1'b1; end
                drain <= drain - 8'd1;
            end
            if (run) begin
                fold_v <= 1'b1;
                fold_d <= g0 ^ {g1[15:0], g1[31:16]} ^ {g2[7:0], g2[23:0]};
                sub0 <= crcf(sub0, g0);
                sub1 <= crcf(sub1, g1);
                sub2 <= crcf(sub2, g2);
            end
        end
    end
endmodule
