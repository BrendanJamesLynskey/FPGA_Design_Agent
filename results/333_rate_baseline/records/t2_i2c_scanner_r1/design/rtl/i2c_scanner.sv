// i2c_scanner: probes addresses FIRST_ADDR..LAST_ADDR (write, no data byte) on an open-drain bus.
// Slot timeline per probe (each slot lasts QUARTER clocks, counted only once SCL reads high in a wait slot):
//   0 idle (SCL=1,SDA=1,wait) | 1 START | 2 SCL low | 3..34 eight bits x 4 slots | 35..38 ACK bit | 39..41 STOP
module i2c_scanner #(
    parameter int QUARTER        = 250,
    parameter int TIMEOUT_CYCLES = 100000,
    parameter int FIRST_ADDR     = 8,
    parameter int LAST_ADDR      = 119
) (
    input  logic         clk,
    input  logic         rst,        // synchronous, active high
    input  logic         start,      // one-cycle pulse; ignored while busy
    input  logic         scl_in,     // synchronised bus level
    input  logic         sda_in,     // synchronised bus level
    output logic         scl_low,    // 1 = drive SCL low, 0 = release
    output logic         sda_low,    // 1 = drive SDA low, 0 = release
    output logic         busy,
    output logic         done,
    output logic [7:0]   count,
    output logic [7:0]   lowest,
    output logic [127:0] map
);
    localparam int LAST_SLOT = 41;

    logic [6:0]  addr;
    logic [5:0]  si;
    logic [8:0]  cnt;
    logic [16:0] tmo;
    logic        ack;

    // slot decode (combinational on registers)
    logic s_scl, s_sda, s_wait, s_sample;
    logic [4:0] j;
    logic [7:0] abyte;
    always_comb begin
        abyte    = {addr, 1'b0};
        j        = si[4:0] - 5'd3;
        s_scl    = 1'b1;
        s_sda    = 1'b1;
        s_wait   = 1'b0;
        s_sample = 1'b0;
        if (si == 6'd0) begin
            s_wait = 1'b1;
        end else if (si == 6'd1) begin
            s_sda = 1'b0;
        end else if (si == 6'd2) begin
            s_scl = 1'b0;
            s_sda = 1'b0;
        end else if (si <= 6'd34) begin
            s_sda = abyte[3'd7 - j[4:2]];
            case (j[1:0])
                2'd0:    s_scl = 1'b0;
                2'd1:    s_wait = 1'b1;
                default: ;
            endcase
        end else begin
            case (si)
                6'd35:   begin s_scl = 1'b0; end
                6'd36:   begin s_wait = 1'b1; end
                6'd37:   begin s_sample = 1'b1; end
                6'd39:   begin s_scl = 1'b0; s_sda = 1'b0; end
                6'd40:   begin s_sda = 1'b0; s_wait = 1'b1; end
                default: ;
            endcase
        end
    end

    logic [8:0] cnt_n;
    assign cnt_n = cnt + 9'd1;

    logic stalled, slot_end, last_slot, tmo_hit, last_addr;
    assign stalled   = s_wait && !scl_in;
    assign tmo_hit   = stalled && (tmo >= 17'(TIMEOUT_CYCLES));  // tmo counts stalled clocks; abort once TIMEOUT_CYCLES is exceeded
    assign slot_end  = !stalled && (cnt_n == 9'(QUARTER));
    assign last_slot = (si == 6'(LAST_SLOT));
    assign last_addr = (addr == 7'(LAST_ADDR));

    always_ff @(posedge clk) begin
        if (rst) begin
            busy    <= 1'b0;
            done    <= 1'b0;
            count   <= 8'd0;
            lowest  <= 8'hFF;
            map     <= 128'd0;
            addr    <= 7'(FIRST_ADDR);
            si      <= 6'd0;
            cnt     <= 9'd0;
            tmo     <= 17'd0;
            ack     <= 1'b0;
            scl_low <= 1'b0;
            sda_low <= 1'b0;
        end else begin
            // registered open-drain drive: pins follow the slot, released when idle
            scl_low <= busy && !s_scl;
            sda_low <= busy && !s_sda;

            if (busy) begin
                if (stalled) begin
                    tmo <= tmo + 17'd1;
                    if (tmo_hit) begin
                        // stretch too long: abort this probe, no ACK recorded, go to the next address
                        ack <= 1'b0;
                        si  <= 6'd0;
                        cnt <= 9'd0;
                        tmo <= 17'd0;
                        if (last_addr) begin
                            busy <= 1'b0;
                            done <= 1'b1;
                        end else begin
                            addr <= addr + 7'd1;
                        end
                    end
                end else begin
                    cnt <= cnt_n;
                    tmo <= 17'd0;
                    if (s_sample && (cnt_n == 9'(QUARTER))) ack <= !sda_in;
                    if (slot_end) begin
                        cnt <= 9'd0;
                        if (last_slot) begin
                            si  <= 6'd0;
                            ack <= 1'b0;
                            if (ack) begin
                                map[addr] <= 1'b1;
                                count     <= count + 8'd1;
                                if (addr < lowest[6:0] || lowest == 8'hFF) lowest <= {1'b0, addr};
                            end
                            if (last_addr) begin
                                busy <= 1'b0;
                                done <= 1'b1;
                            end else begin
                                addr <= addr + 7'd1;
                            end
                        end else begin
                            si <= si + 6'd1;
                        end
                    end
                end
            end else if (start) begin
                // start command: clear results, begin at FIRST_ADDR
                map    <= 128'd0;
                count  <= 8'd0;
                lowest <= 8'hFF;
                busy   <= 1'b1;
                done   <= 1'b0;
                ack    <= 1'b0;
                addr   <= 7'(FIRST_ADDR);
                si     <= 6'd0;
                cnt    <= 9'd0;
                tmo    <= 17'd0;
            end
        end
    end
endmodule
