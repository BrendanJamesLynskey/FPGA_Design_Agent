// adt_i2c: open-drain I2C master and configure / periodic-read sequencer for the ADT7420 (address 0x4B).
// One transaction = a list of ops (START, WR byte, RESTART, RD byte, STOP); an op = a list of quarter-bit
// slots of QUARTER clocks each. Needs QUARTER >= 4. scl_in / sda_in are already synchronised.
// Readings chosen where the spec allows two: a NACK in any configure transfer aborts the whole configure
// (STOP, NACK set, CONFIGURED stays 0, no periodic reads); a NACK in a read drops only that reading.
// The first periodic read starts PERIOD_CYCLES after the configure sequence began its final STOP slot
// plus a lead of 2*QUARTER (tmr preload), so that its START falls about PERIOD_CYCLES after the STOP
// seen on the bus; later reads start PERIOD_CYCLES after the start of the previous one.
// rd_active (added): 1 while a periodic read is running (busy and txn 3); the top leaves it out of STATUS BUSY
// (spec: BUSY follows configure; BUSY during a periodic read is not fixed by the spec, reading chosen: 0).
module adt_i2c #(
    parameter int QUARTER        = 250,
    parameter int PERIOD_CYCLES  = 25000000,
    parameter int TIMEOUT_CYCLES = 100000
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        go,          // configure request (ignored while busy)
    input  logic [15:0] thigh,
    input  logic [15:0] tlow,
    input  logic        scl_in,
    input  logic        sda_in,
    output logic        scl_low,     // 1 = pull SCL low, 0 = release
    output logic        sda_low,
    output logic        busy,
    output logic        rd_active,
    output logic        configured,
    output logic        nack,
    output logic        rd_valid,    // one-clock pulse: rd_data is a good reading
    output logic [15:0] rd_data
);
    localparam int QW   = (QUARTER > 4) ? $clog2(QUARTER) : 3;
    localparam int CRED = (QUARTER > 4) ? 3 : 0;
    localparam int TW   = (TIMEOUT_CYCLES > 1) ? $clog2(TIMEOUT_CYCLES) : 1;
    localparam int PW   = (PERIOD_CYCLES > 1) ? $clog2(PERIOD_CYCLES) : 1;
    localparam int LEAD = (PERIOD_CYCLES > 8 * QUARTER) ? 2 * QUARTER : 0;
    localparam logic [QW-1:0] QLAST = QW'(QUARTER - 1);
    localparam logic [QW-1:0] QCRED = QW'(CRED);
    localparam logic [TW-1:0] TLAST = TW'(TIMEOUT_CYCLES - 1);
    localparam logic [PW-1:0] PLAST = PW'(PERIOD_CYCLES - 1);
    localparam logic [PW-1:0] PLEAD = PW'(LEAD);

    localparam logic [2:0] K_START = 3'd0, K_RESTART = 3'd1, K_WR = 3'd2, K_RD = 3'd3, K_STOP = 3'd4;

    logic [1:0]    txn;
    logic [2:0]    opi;
    logic [5:0]    sl;
    logic [QW-1:0] cnt;
    logic [TW-1:0] stall;
    logic          seen, scl_prev, abort, polling, due;
    logic [PW-1:0] tmr;
    logic [15:0]   th_s, tl_s, rsh;

    logic [2:0] kind;
    logic [7:0] wdata;
    logic       rack;
    logic       cs_scl, cs_sda, last_slot, sample;
    logic [1:0] q;
    logic [3:0] bi;

    assign q  = sl[1:0];
    assign bi = sl[5:2];
    assign rd_active = busy && (txn == 2'd3);

    // ---- op decode -------------------------------------------------------------------------
    always_comb begin
        kind  = K_STOP;
        wdata = 8'h00;
        rack  = 1'b0;
        case (txn)
            2'd0: begin
                case (opi)
                    3'd0:    kind = K_START;
                    3'd1:    begin kind = K_WR; wdata = 8'h96; end
                    3'd2:    begin kind = K_WR; wdata = 8'h03; end
                    3'd3:    begin kind = K_WR; wdata = 8'h90; end
                    default: kind = K_STOP;
                endcase
            end
            2'd1: begin
                case (opi)
                    3'd0:    kind = K_START;
                    3'd1:    begin kind = K_WR; wdata = 8'h96; end
                    3'd2:    begin kind = K_WR; wdata = 8'h04; end
                    3'd3:    begin kind = K_WR; wdata = th_s[15:8]; end
                    3'd4:    begin kind = K_WR; wdata = th_s[7:0]; end
                    default: kind = K_STOP;
                endcase
            end
            2'd2: begin
                case (opi)
                    3'd0:    kind = K_START;
                    3'd1:    begin kind = K_WR; wdata = 8'h96; end
                    3'd2:    begin kind = K_WR; wdata = 8'h06; end
                    3'd3:    begin kind = K_WR; wdata = tl_s[15:8]; end
                    3'd4:    begin kind = K_WR; wdata = tl_s[7:0]; end
                    default: kind = K_STOP;
                endcase
            end
            default: begin
                case (opi)
                    3'd0:    kind = K_START;
                    3'd1:    begin kind = K_WR; wdata = 8'h96; end
                    3'd2:    begin kind = K_WR; wdata = 8'h00; end
                    3'd3:    kind = K_RESTART;
                    3'd4:    begin kind = K_WR; wdata = 8'h97; end
                    3'd5:    begin kind = K_RD; rack = 1'b0; end
                    3'd6:    begin kind = K_RD; rack = 1'b1; end
                    default: kind = K_STOP;
                endcase
            end
        endcase
        if (abort) kind = K_STOP;
    end

    // ---- slot levels (1 = released) ----------------------------------------------------------
    always_comb begin
        cs_scl    = 1'b1;
        cs_sda    = 1'b1;
        last_slot = 1'b0;
        sample    = 1'b0;
        case (kind)
            K_START: begin
                cs_scl    = (q != 2'd2);
                cs_sda    = (q == 2'd0);
                last_slot = (q == 2'd2);
            end
            K_RESTART: begin
                cs_scl    = (q == 2'd1) || (q == 2'd2);
                cs_sda    = (q <= 2'd1);
                last_slot = (q == 2'd3);
            end
            K_WR: begin
                cs_scl    = (q == 2'd1) || (q == 2'd2);
                cs_sda    = bi[3] ? 1'b1 : wdata[~bi[2:0]];
                last_slot = (sl == 6'd35);
                sample    = (q == 2'd2) && bi[3];
            end
            K_RD: begin
                cs_scl    = (q == 2'd1) || (q == 2'd2);
                cs_sda    = bi[3] ? rack : 1'b1;
                last_slot = (sl == 6'd35);
                sample    = (q == 2'd2) && !bi[3];
            end
            default: begin   // K_STOP
                cs_scl    = (q != 2'd0);
                cs_sda    = (q == 2'd2);
                last_slot = (q == 2'd2);
            end
        endcase
    end

    wire acc_go   = go && !busy;
    wire slot_end = busy && seen && (cnt == QLAST);
    wire nack_now = slot_end && sample && (kind == K_WR) && sda_in && !abort;
    wire rd_done  = slot_end && last_slot && (kind == K_STOP) && !abort && (txn == 2'd3);

    // ---- control ---------------------------------------------------------------------------
    always_ff @(posedge clk) begin
        rd_valid <= 1'b0;
        if (rst) begin
            busy       <= 1'b0;
            configured <= 1'b0;
            nack       <= 1'b0;
            polling    <= 1'b0;
            due        <= 1'b0;
            abort      <= 1'b0;
            txn        <= 2'd0;
            opi        <= 3'd0;
            sl         <= 6'd0;
            cnt        <= '0;
            stall      <= '0;
            seen       <= 1'b0;
            scl_prev   <= 1'b1;
            tmr        <= '0;
            scl_low    <= 1'b0;
            sda_low    <= 1'b0;
        end else begin
            scl_low <= busy && !cs_scl;
            sda_low <= busy && !cs_sda;

            if (polling) begin
                if (tmr == PLAST) begin
                    tmr <= '0;
                    due <= 1'b1;
                end else begin
                    tmr <= tmr + 1'b1;
                end
            end

            if (!busy) begin
                if (acc_go) begin
                    busy       <= 1'b1;
                    configured <= 1'b0;
                    nack       <= 1'b0;
                    polling    <= 1'b0;
                    due        <= 1'b0;
                    abort      <= 1'b0;
                    txn        <= 2'd0;
                    opi        <= 3'd0;
                    sl         <= 6'd0;
                    cnt        <= '0;
                    stall      <= '0;
                    seen       <= 1'b0;
                    scl_prev   <= 1'b1;
                end else if (due) begin
                    busy       <= 1'b1;
                    due        <= 1'b0;
                    abort      <= 1'b0;
                    txn        <= 2'd3;
                    opi        <= 3'd0;
                    sl         <= 6'd0;
                    cnt        <= '0;
                    stall      <= '0;
                    seen       <= 1'b0;
                    scl_prev   <= 1'b1;
                end
            end else if (!seen) begin
                // slot just loaded: a slot that releases SCL waits until SCL reads high (clock stretching)
                if (!cs_scl || scl_prev || scl_in) begin
                    seen <= 1'b1;
                    cnt  <= (cs_scl && !scl_prev) ? QCRED : {{(QW-1){1'b0}}, 1'b1};
                end else begin
                    stall <= stall + 1'b1;
                    if (stall == TLAST) begin
                        stall <= '0;
                        if (abort) begin
                            busy  <= 1'b0;
                            abort <= 1'b0;
                        end else begin
                            nack     <= 1'b1;
                            abort    <= 1'b1;
                            sl       <= 6'd0;
                            scl_prev <= 1'b0;
                        end
                    end
                end
            end else if (cnt != QLAST) begin
                cnt <= cnt + 1'b1;
            end else begin
                // end of a slot
                cnt      <= '0;
                seen     <= 1'b0;
                stall    <= '0;
                scl_prev <= cs_scl;
                if (nack_now) begin
                    nack  <= 1'b1;
                    abort <= 1'b1;
                    sl    <= 6'd0;
                end else if (!last_slot) begin
                    sl <= sl + 6'd1;
                end else if (kind != K_STOP) begin
                    opi <= opi + 3'd1;
                    sl  <= 6'd0;
                end else if (abort) begin
                    busy  <= 1'b0;
                    abort <= 1'b0;
                end else if (txn == 2'd3) begin
                    busy     <= 1'b0;
                    rd_valid <= 1'b1;
                end else if (txn == 2'd2) begin
                    busy       <= 1'b0;
                    configured <= 1'b1;
                    polling    <= 1'b1;
                    tmr        <= PLEAD;
                    due        <= 1'b0;
                end else begin
                    txn <= txn + 2'd1;
                    opi <= 3'd0;
                    sl  <= 6'd0;
                end
            end
        end
    end

    // ---- datapath (no reset) ---------------------------------------------------------------
    always_ff @(posedge clk) begin
        if (acc_go) begin
            th_s <= thigh;
            tl_s <= tlow;
        end
        if (slot_end && sample && (kind == K_RD)) rsh <= {rsh[14:0], sda_in};
        if (rd_done) rd_data <= rsh;
    end
endmodule
