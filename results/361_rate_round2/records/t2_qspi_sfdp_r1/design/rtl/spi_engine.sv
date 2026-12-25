// spi_engine: two fixed read-only SPI transactions, mode 0, SCK half period HALF clocks.
// Transaction 1: 0x9F, read 3 bytes.  Transaction 2: 0x5A, 24-bit address 0, 8 dummy clocks, read 16 bytes.
// Reset model "reprogram": every register has an initial value, there is no reset input.
module spi_engine #(
    parameter int HALF = 10
) (
    input  logic         clk,
    input  logic         start,      // one-cycle request; ignored while busy
    output logic         busy,
    output logic         done,
    output logic [23:0]  id_o,
    output logic [127:0] sfdp_o,     // byte 0 in [7:0]
    output logic         csn,
    output logic         mosi,
    output logic         sck,
    input  logic         miso        // asynchronous, from the flash
);
    localparam logic [15:0] LAST   = 16'(2 * HALF - 1);
    localparam logic [15:0] HIGHAT = 16'(HALF - 1);
    localparam logic [15:0] SMPAT  = 16'(2 * HALF - 2);

    typedef enum logic [1:0] {S_IDLE = 2'd0, S_START = 2'd1, S_BITS = 2'd2, S_GAP = 2'd3} state_t;

    state_t        state = S_IDLE;
    logic          txn2  = 1'b0;           // 0: JEDEC ID transaction, 1: SFDP transaction
    logic [15:0]   cnt   = 16'd0;
    logic [7:0]    bitcnt = 8'd0;
    logic [127:0]  rx    = 128'd0;
    logic [23:0]   id_r  = 24'd0;
    logic [127:0]  sfdp_r = 128'd0;
    logic          busy_r = 1'b0;
    logic          done_r = 1'b0;
    logic          csn_r  = 1'b1;
    logic          mosi_r = 1'b0;
    logic          sck_r  = 1'b0;
    logic          miso_s;

    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_miso_sync (
        .src_clk(1'b0), .src_in(miso), .dest_clk(clk), .dest_out(miso_s));

    // Only the two command constants exist in the design: 0x9F and 0x5A.
    function automatic logic out_bit(input logic t2, input logic [7:0] idx);
        logic [7:0] cmd;
        cmd = t2 ? 8'h5A : 8'h9F;
        if (idx < 8'd8) out_bit = cmd[3'(7 - idx)];
        else            out_bit = 1'b0;
    endfunction

    wire [7:0] total   = txn2 ? 8'd168 : 8'd32;
    wire [7:0] rdstart = txn2 ? 8'd40  : 8'd8;
    wire [7:0] bit_nxt = bitcnt + 8'd1;

    always_ff @(posedge clk) begin
        case (state)
            S_IDLE: begin
                if (start && !busy_r) begin
                    busy_r <= 1'b1;
                    done_r <= 1'b0;
                    txn2   <= 1'b0;
                    state  <= S_START;
                end
            end
            S_START: begin
                csn_r  <= 1'b0;
                mosi_r <= out_bit(txn2, 8'd0);
                cnt    <= 16'd0;
                bitcnt <= 8'd0;
                state  <= S_BITS;
            end
            S_BITS: begin
                if (cnt == LAST) begin
                    cnt   <= 16'd0;
                    sck_r <= 1'b0;
                    if (bit_nxt == total) begin
                        csn_r  <= 1'b1;
                        mosi_r <= 1'b0;
                        if (!txn2) begin
                            id_r  <= rx[23:0];
                            state <= S_GAP;
                        end else begin
                            for (int w = 0; w < 4; w++)
                                sfdp_r[32*w +: 32] <= {rx[127 - 8*(4*w+3) -: 8], rx[127 - 8*(4*w+2) -: 8],
                                                       rx[127 - 8*(4*w+1) -: 8], rx[127 - 8*(4*w) -: 8]};
                            busy_r <= 1'b0;
                            done_r <= 1'b1;
                            state  <= S_IDLE;
                        end
                    end else begin
                        bitcnt <= bit_nxt;
                        mosi_r <= out_bit(txn2, bit_nxt);
                    end
                end else begin
                    cnt <= cnt + 16'd1;
                    if (cnt == HIGHAT) sck_r <= 1'b1;
                    // sample late in the high phase, after the 2-flop synchroniser has caught up
                    if (cnt == SMPAT && bitcnt >= rdstart) rx <= {rx[126:0], miso_s};
                end
            end
            default: begin  // S_GAP: CSN high for HALF clocks between the transactions
                if (cnt >= 16'(HALF - 1)) begin
                    txn2  <= 1'b1;
                    state <= S_START;
                end else cnt <= cnt + 16'd1;
            end
        endcase
    end

    assign busy   = busy_r;
    assign done   = done_r;
    assign id_o   = id_r;
    assign sfdp_o = sfdp_r;
    assign csn    = csn_r;
    assign mosi   = mosi_r;
    assign sck    = sck_r;
endmodule
