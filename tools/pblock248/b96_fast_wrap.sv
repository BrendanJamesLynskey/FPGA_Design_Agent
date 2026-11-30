// b96_fast_wrap.sv (brief 248): the wire-to-wire fast path of b96_kr260_10g's default build (RATE_MATCH = 0, the 97C receive path) without the GT and the
// host registers, for out-of-context place-and-route. It is the receive path (rx_path_legacy: pcs_rx, mac64_rx, trade64), the go-pulse and event crossings, and the
// transmit path (tx_path) exactly as b96_core.sv's g_old branch instantiates them, with the GT's RXDATA and the configuration registered at the boundary
// (as the GT and the host's hs_vec would) and the transmit word and the counters left as ports. The clocks are rx_clk (RXUSRCLK2) and tx_clk (TXUSRCLK2).
module b96_fast_wrap import b96_pkg::*; (
    input  logic        rx_clk, tx_clk,
    input  logic        rst_rx_i, rst_tx_i,
    input  logic [63:0] gt_rx_d_i,
    input  logic [CFGW-1:0] cfg_rx_i, cfg_tx_i,
    input  logic        clr_rx_i, seq_rx_i, clr_tx_i, seq_tx_i, gen_tx_i,
    output logic [63:0] gt_tx_d,
    output logic        lock,
    output logic [32 * 18 - 1:0] rx_vec,
    output logic [32 * 26 - 1:0] tx_vec
);
    localparam int NRXW_OLD = 18;
    localparam int NTXW = 26;
    localparam bit GO_REG = 1'b1;
    logic rst_rx, rst_tx, clr_rx, seq_rx, clr_tx, seq_tx, gen_tx;
    logic [63:0] rx_data;
    logic [CFGW-1:0] cfg_rx, cfg_tx;
    always_ff @(posedge rx_clk) begin
        rst_rx <= rst_rx_i; rx_data <= gt_rx_d_i; cfg_rx <= cfg_rx_i; clr_rx <= clr_rx_i; seq_rx <= seq_rx_i;
    end
    always_ff @(posedge tx_clk) begin
        rst_tx <= rst_tx_i; cfg_tx <= cfg_tx_i; clr_tx <= clr_tx_i; seq_tx <= seq_tx_i; gen_tx <= gen_tx_i;
    end
    logic        r_fire, r_sop, r_feed, r_order, r_probe, r_verdict_v, r_verdict_bad;
    logic [15:0] r_inst;
    logic [31:0] r_price, r_qty, r_seq, r_verdict_seq;
    logic        go_t, sop_t, feed_t, order_t, probe_t;
    logic [15:0] go_inst;
    logic [31:0] go_price, go_qty, go_seq, vd_seq;
    logic        vd_v, vd_bad;
    rx_path_legacy #(.NRXW(NRXW_OLD)) u_rx (.clk(rx_clk), .rst(rst_rx), .cfg(cfg_rx), .clr_p(clr_rx), .seq_p(seq_rx), .gt_d(rx_data), .fire(r_fire), .o_inst(r_inst),
        .o_price(r_price), .o_qty(r_qty), .o_seq(r_seq), .verdict_v(r_verdict_v), .verdict_bad(r_verdict_bad), .verdict_seq(r_verdict_seq), .rx_sop(r_sop),
        .cls_feed(r_feed), .cls_order(r_order), .cls_probe(r_probe), .lock(lock), .rx_vec(rx_vec));
    xpm_cdc_pulse #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .REG_OUTPUT(GO_REG), .RST_USED(0), .SIM_ASSERT_CHK(0)) u_p_go (.src_clk(rx_clk), .src_pulse(r_fire), .src_rst(1'b0), .dest_clk(tx_clk), .dest_pulse(go_t), .dest_rst(1'b0));
    xpm_cdc_pulse #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .RST_USED(0), .SIM_ASSERT_CHK(0)) u_p_so (.src_clk(rx_clk), .src_pulse(r_sop), .src_rst(1'b0), .dest_clk(tx_clk), .dest_pulse(sop_t), .dest_rst(1'b0));
    xpm_cdc_pulse #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .RST_USED(0), .SIM_ASSERT_CHK(0)) u_p_fe (.src_clk(rx_clk), .src_pulse(r_feed), .src_rst(1'b0), .dest_clk(tx_clk), .dest_pulse(feed_t), .dest_rst(1'b0));
    xpm_cdc_pulse #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .RST_USED(0), .SIM_ASSERT_CHK(0)) u_p_or (.src_clk(rx_clk), .src_pulse(r_order), .src_rst(1'b0), .dest_clk(tx_clk), .dest_pulse(order_t), .dest_rst(1'b0));
    xpm_cdc_pulse #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .REG_OUTPUT(1), .RST_USED(0), .SIM_ASSERT_CHK(0)) u_p_pr (.src_clk(rx_clk), .src_pulse(r_probe), .src_rst(1'b0), .dest_clk(tx_clk), .dest_pulse(probe_t), .dest_rst(1'b0));
    xpm_cdc_array_single #(.DEST_SYNC_FF(3), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0), .WIDTH(146)) u_bus (
        .src_clk(rx_clk), .src_in({r_verdict_v, r_verdict_bad, r_verdict_seq, r_inst, r_price, r_qty, r_seq}), .dest_clk(tx_clk),
        .dest_out({vd_v, vd_bad, vd_seq, go_inst, go_price, go_qty, go_seq}));
    tx_path #(.NTXW(NTXW)) u_tx (.clk(tx_clk), .rst(rst_tx), .cfg(cfg_tx), .clr_p(clr_tx), .seq_p(seq_tx), .gen_go_p(gen_tx), .go_p(go_t), .go_inst, .go_price,
        .go_qty, .go_seq, .verdict_v(vd_v), .verdict_bad(vd_bad), .verdict_seq(vd_seq), .rx_sop_p(sop_t), .rx_feed_p(feed_t), .rx_order_p(order_t),
        .rx_probe_p(probe_t), .gt_d(gt_tx_d), .tx_vec(tx_vec));
endmodule
