// spi_ctrl.sv: start-up SCK cycles, then RDID (0x9F + 3 bytes) and RSFDP (0x5A, address 0,
// 8 dummy clocks, 16 bytes), SPI mode 0, MSB first. Every transition happens on a half-period tick.
module spi_ctrl #(
    parameter int HALF               = 10,
    parameter int STARTUP_SCK_CYCLES = 8
) (
    input  logic         clk,
    input  logic         rst,        // synchronous, active high
    input  logic         start,      // one-cycle pulse: CTRL written with bit 0 set
    input  logic         miso,       // already synchronised
    output logic         busy,
    output logic         done,
    output logic [23:0]  id,
    output logic [127:0] sfdp,       // little-endian words, SFDP0 in [31:0]
    output logic         csn,
    output logic         sck,
    output logic         mosi
);
    typedef enum logic [2:0] {S_START, S_IDLE, S_SETUP, S_BITS, S_HOLD, S_GAP} state_t;
    state_t st;

    logic [15:0]  cnt;
    logic         tick;
    logic         txn2;       // 0: RDID (0x9F), 1: RSFDP (0x5A)
    logic [7:0]   bitidx;
    logic [7:0]   su_cnt;
    logic [127:0] sh;
    logic [127:0] sh_sw;

    assign tick = (cnt == 16'(HALF - 1));

    wire [7:0] cmd        = txn2 ? 8'h5A : 8'h9F;   // the only two command bytes
    wire [7:0] data_start = txn2 ? 8'd40 : 8'd8;
    wire [7:0] last_idx   = txn2 ? 8'd167 : 8'd31;
    wire [7:0] nidx       = bitidx + 8'd1;

    always_comb begin
        sh_sw = '0;
        for (int i = 0; i < 4; i++) begin
            for (int j = 0; j < 4; j++) begin
                sh_sw[32*i + 8*j +: 8] = sh[127 - 8*(4*i + j) -: 8];
            end
        end
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            st     <= S_START;
            cnt    <= '0;
            busy   <= 1'b0;
            done   <= 1'b0;
            csn    <= 1'b1;
            sck    <= 1'b0;
            mosi   <= 1'b0;
            txn2   <= 1'b0;
            bitidx <= '0;
            su_cnt <= '0;
            id     <= '0;
            sfdp   <= '0;
            sh     <= '0;
        end else begin
            cnt <= tick ? 16'd0 : cnt + 16'd1;
            // A start while BUSY is 0 begins a run; it is taken at once and the run waits for the
            // start-up cycles to end (reading chosen, as model.py).
            if (start && !busy) begin
                busy <= 1'b1;
                done <= 1'b0;
            end
            case (st)
                S_START: begin
                    if (tick) begin
                        sck <= ~sck;
                        if (sck) begin
                            su_cnt <= su_cnt + 8'd1;
                            if (su_cnt == 8'(STARTUP_SCK_CYCLES - 1)) st <= S_IDLE;
                        end
                    end
                end
                S_IDLE: begin
                    if (busy) begin
                        csn    <= 1'b0;
                        cnt    <= '0;          // full HALF of CSN setup before the first SCK rise
                        txn2   <= 1'b0;
                        bitidx <= '0;
                        mosi   <= 1'b1;        // bit 7 of 0x9F
                        st     <= S_SETUP;
                    end
                end
                S_SETUP: begin
                    if (tick) st <= S_BITS;
                end
                S_BITS: begin
                    if (tick) begin
                        sck <= ~sck;
                        if (!sck) begin        // rising edge: sample MISO in the data phase
                            if (bitidx >= data_start) sh <= {sh[126:0], miso};
                        end else begin         // falling edge: next bit out
                            bitidx <= nidx;
                            mosi   <= (nidx < 8'd8) ? cmd[~nidx[2:0]] : 1'b0;
                            if (bitidx == last_idx) st <= S_HOLD;
                        end
                    end
                end
                S_HOLD: begin
                    if (tick) begin
                        csn <= 1'b1;
                        if (!txn2) begin
                            id <= sh[23:0];
                            st <= S_GAP;
                        end else begin
                            sfdp <= sh_sw;
                            busy <= 1'b0;
                            done <= 1'b1;
                            st   <= S_IDLE;
                        end
                    end
                end
                S_GAP: begin
                    if (tick) begin
                        csn    <= 1'b0;
                        cnt    <= '0;
                        txn2   <= 1'b1;
                        bitidx <= '0;
                        mosi   <= 1'b0;        // bit 7 of 0x5A
                        st     <= S_SETUP;
                    end
                end
                default: st <= S_START;
            endcase
        end
    end
endmodule
