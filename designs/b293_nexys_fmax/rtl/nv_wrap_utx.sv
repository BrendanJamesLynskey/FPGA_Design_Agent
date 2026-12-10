// nv_wrap_utx.sv: harness wrapper around ip_lib/ipv4_udp_tx (brief 293); same ports toward nv_core as nv_wrap_adc.
//
// Source: while fewer than NCYC clocks have passed since `start`, whenever the block is ready for a payload, a datagram
// of lfsr[4:0] + 1 payload bytes (1 to 32) is sent: destination MAC, IP and ports from the LFSR at that clock, payload
// bytes from lfsr[7:0] at the clock each byte is offered. Sink: the output is ready unless lfsr[17:16] == 0 (about 1 clock
// in 4 low). Every output byte accepted is folded with its tlast, and the two event strobes with it. After NCYC the source
// stops; 4096 clocks later (longer than any frame needs) `fin` rises.

module nv_wrap_utx #(
    parameter         RAM         = "bram",
    parameter int     MAX_PAYLOAD = 1472,
    parameter int     NCYC        = 1 << 20
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        start,
    input  logic [31:0] lfsr,
    output logic        fold_v,
    output logic [31:0] fold_d,
    output logic        fin
);
    localparam logic [47:0] OWN_MAC = 48'h0200_0000_0293;
    localparam logic [31:0] OWN_IP  = 32'hC0A8_0293;

    typedef enum logic [2:0] {G_RST, G_IDLE, G_SEND, G_WAIT, G_FLUSH} state_t;
    state_t      st;
    logic [31:0] cyc;
    logic [5:0]  len, idx;
    logic [7:0]  s_data;
    logic        s_valid, s_last, s_ready;
    logic [47:0] d_mac;
    logic [31:0] d_ip;
    logic [15:0] sp, dp;
    logic [7:0]  m_data;
    logic        m_valid, m_last, m_ready, ev_sent, ev_long;
    logic        drst;                  // the block's reset: the board's, and a few clocks at every start (its datagram identification counts)

    ipv4_udp_tx #(.MAX_PAYLOAD(MAX_PAYLOAD), .CSUM(1), .TTL(64), .RAM(RAM)) u_dut (
        .clk(clk), .rst(drst), .own_mac(OWN_MAC), .own_ip(OWN_IP),
        .s_axis_tdata(s_data), .s_axis_tvalid(s_valid), .s_axis_tready(s_ready), .s_axis_tlast(s_last),
        .s_dst_mac(d_mac), .s_dst_ip(d_ip), .s_src_port(sp), .s_dst_port(dp),
        .m_axis_tdata(m_data), .m_axis_tvalid(m_valid), .m_axis_tready(m_ready), .m_axis_tlast(m_last),
        .ev_sent(ev_sent), .ev_too_long(ev_long));

    logic active;
    always_ff @(posedge clk) begin
        m_ready <= (lfsr[17:16] != 2'd0);
        fold_v  <= (m_valid && m_ready) || ev_sent || ev_long;
        fold_d  <= {19'd0, ev_long, ev_sent, 1'b0, (m_valid && m_ready), m_last, m_data};
        if (rst) begin
            st <= G_IDLE; fin <= 1'b0; cyc <= '0; s_valid <= 1'b0; s_last <= 1'b0; s_data <= '0; idx <= '0; len <= '0;
            active <= 1'b0; drst <= 1'b1;
        end else begin
            if (fin) fold_v <= 1'b0;
            if (start) begin st <= G_RST; fin <= 1'b0; cyc <= '0; active <= 1'b1; drst <= 1'b1; s_valid <= 1'b0; s_last <= 1'b0; end
            else if (active) begin
                cyc <= cyc + 32'd1;
                case (st)
                    G_RST: if (cyc == 32'd7) begin drst <= 1'b0; st <= G_IDLE; cyc <= '0; end
                    G_IDLE: begin
                        if (cyc >= 32'(NCYC)) begin st <= G_FLUSH; cyc <= '0; end
                        else if (s_ready) begin
                            len <= {1'b0, lfsr[4:0]} + 6'd1;
                            d_mac <= {lfsr[15:0], lfsr ^ 32'h5A5A_5A5A};
                            d_ip  <= {lfsr[7:0], lfsr[31:8]};
                            sp    <= lfsr[31:16] ^ lfsr[15:0];
                            dp    <= {lfsr[3:0], lfsr[31:20]};
                            st    <= G_SEND; idx <= '0;
                        end
                    end
                    G_SEND: begin
                        if (!s_valid) begin
                            s_valid <= 1'b1; s_data <= lfsr[7:0]; s_last <= (len == 6'd1);
                        end else if (s_ready) begin
                            if (s_last) begin s_valid <= 1'b0; s_last <= 1'b0; st <= G_WAIT; end
                            else begin
                                idx <= idx + 6'd1; s_data <= lfsr[7:0]; s_last <= (idx + 6'd2 == len);
                            end
                        end
                    end
                    G_WAIT: st <= G_IDLE;
                    default: if (cyc == 32'd4095) begin fin <= 1'b1; active <= 1'b0; end
                endcase
            end
        end
    end
endmodule
