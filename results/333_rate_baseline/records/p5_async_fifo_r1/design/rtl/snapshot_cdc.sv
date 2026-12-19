// Snapshot of the three clk_rd counters carried to clk_wr by one xpm_cdc_handshake.
// req (clk_rd pulse) captures the counters at that instant; requests that arrive while a transfer is
// running are merged into one further transfer. dst_valid (clk_wr pulse) accompanies the new values.
module snapshot_cdc #(
    parameter int CW = 32,
    parameter int SYNC_STAGES = 2
) (
    input  logic          clk_rd,
    input  logic          rst_rd,
    input  logic          req,
    input  logic [CW-1:0] cnt_wr,
    input  logic [CW-1:0] cnt_err,
    input  logic [CW-1:0] cnt_unf,
    input  logic          clk_wr,
    output logic          dst_valid,
    output logic [CW-1:0] dst_wr,
    output logic [CW-1:0] dst_err,
    output logic [CW-1:0] dst_unf
);
    logic                pend;
    logic                send;
    logic                rcv;
    logic [3*CW-1:0]     cap;
    logic [3*CW-1:0]     dout;

    always_ff @(posedge clk_rd) begin
        if (rst_rd) begin
            pend <= 1'b0;
            send <= 1'b0;
        end else begin
            if (req) pend <= 1'b1;
            if (!send && !rcv && (pend || req)) begin
                send <= 1'b1;
                pend <= 1'b0;
            end else if (send && rcv) begin
                send <= 1'b0;
            end
        end
    end

    always_ff @(posedge clk_rd) begin
        if (!send && !rcv) cap <= {cnt_wr, cnt_err, cnt_unf};   // stable while send is high
    end

    xpm_cdc_handshake #(.DEST_EXT_HSK(0), .DEST_SYNC_FF(SYNC_STAGES), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1),
                        .SRC_SYNC_FF(SYNC_STAGES), .WIDTH(3 * CW)) u_hs (
        .src_clk(clk_rd), .src_in(cap), .src_send(send), .src_rcv(rcv),
        .dest_clk(clk_wr), .dest_out(dout), .dest_req(dst_valid), .dest_ack(1'b0));

    assign {dst_wr, dst_err, dst_unf} = dout;
endmodule
