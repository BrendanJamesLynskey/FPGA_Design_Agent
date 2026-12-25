// t2_sequencer: configure sequence, periodic temperature read, MAX/MIN/SAMPLES and the status flags.
// Sensor address 0x4B. Configure = three write transactions (config register 0x03 = 0x90 for 16-bit
// resolution, comparator mode, INT active low; THIGH at 0x04; TLOW at 0x06). Read = pointer write 0x00,
// repeated START, address read, two bytes (ACK, NACK).
// Readings of MAX/MIN compare the raw 16-bit values as unsigned numbers (the golden model's reading;
// the other reading, signed two's complement, is not used). SAMPLES wraps at 2^32.
// A configure written while BUSY is ignored.
// Reading period: the read timer starts when the configure command is accepted (not when the configure
// sequence ends), so the first reading comes PERIOD_CYCLES after the command and the readings follow
// every PERIOD_CYCLES, start to start. (Other reading: count from the end of the sequence; the bench's
// window for the first reading needs the first one.) A reading is taken only when CONFIGURED.
module t2_sequencer #(
    parameter int PERIOD_CYCLES = 100000000
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        cfg_req,
    input  logic [15:0] thigh,
    input  logic [15:0] tlow,
    output logic        busy,
    output logic        configured,
    output logic        valid,
    output logic        nack,
    output logic [15:0] temp,
    output logic [15:0] mx,
    output logic [15:0] mn,
    output logic [31:0] samples,
    // I2C engine
    output logic        cmd_valid,
    input  logic        cmd_ready,
    output logic [1:0]  cmd,
    output logic [7:0]  cmd_data,
    input  logic        done,
    input  logic [7:0]  rdata,
    input  logic        ack_ev,
    input  logic        ack_n
);
    localparam logic [1:0] C_START = 2'd0;
    localparam logic [1:0] C_STOP  = 2'd1;
    localparam logic [1:0] C_WBYTE = 2'd2;
    localparam logic [1:0] C_RBYTE = 2'd3;
    localparam logic [7:0] A_W     = 8'h96;   // 0x4B << 1
    localparam logic [7:0] A_R     = 8'h97;
    localparam int TW = (PERIOD_CYCLES > 1) ? $clog2(PERIOD_CYCLES) : 1;

    logic          mode_read, tail, failed, nack_hit, due, tmr_run;
    logic [4:0]    pc, xpc;
    logic [TW-1:0] timer;
    logic [15:0]   thigh_s, tlow_s;
    logic [7:0]    hi_b, lo_b;

    // script
    logic [1:0] t_kind;
    logic [7:0] t_data;
    logic       t_last;
    always_comb begin
        t_kind = C_STOP;
        t_data = 8'd0;
        t_last = 1'b0;
        if (!mode_read) begin
            t_last = (pc == 5'd16);
            case (pc)
                5'd0, 5'd5, 5'd11: t_kind = C_START;
                5'd1, 5'd6, 5'd12: begin t_kind = C_WBYTE; t_data = A_W; end
                5'd2:  begin t_kind = C_WBYTE; t_data = 8'h03; end
                5'd3:  begin t_kind = C_WBYTE; t_data = 8'h90; end
                5'd7:  begin t_kind = C_WBYTE; t_data = 8'h04; end
                5'd8:  begin t_kind = C_WBYTE; t_data = thigh_s[15:8]; end
                5'd9:  begin t_kind = C_WBYTE; t_data = thigh_s[7:0]; end
                5'd13: begin t_kind = C_WBYTE; t_data = 8'h06; end
                5'd14: begin t_kind = C_WBYTE; t_data = tlow_s[15:8]; end
                5'd15: begin t_kind = C_WBYTE; t_data = tlow_s[7:0]; end
                default: t_kind = C_STOP;   // 4, 10, 16
            endcase
        end else begin
            t_last = (pc == 5'd7);
            case (pc)
                5'd0, 5'd3: t_kind = C_START;
                5'd1: begin t_kind = C_WBYTE; t_data = A_W; end
                5'd2: begin t_kind = C_WBYTE; t_data = 8'h00; end
                5'd4: begin t_kind = C_WBYTE; t_data = A_R; end
                5'd5: begin t_kind = C_RBYTE; t_data = 8'h00; end   // ACK
                5'd6: begin t_kind = C_RBYTE; t_data = 8'h01; end   // NACK
                default: t_kind = C_STOP;   // 7
            endcase
        end
    end

    // After a missing acknowledge the next command is a STOP, then the sequence ends.
    assign cmd_valid = busy && !tail;
    assign cmd       = nack_hit ? C_STOP : t_kind;
    assign cmd_data  = nack_hit ? 8'd0 : t_data;
    wire   hs        = cmd_valid && cmd_ready;
    wire [15:0] val  = {hi_b, lo_b};

    always_ff @(posedge clk) begin
        // free-running read timer
        if (tmr_run) begin
            if (timer == TW'(PERIOD_CYCLES - 1)) begin
                timer <= '0;
                due   <= 1'b1;
            end else begin
                timer <= timer + 1'b1;
            end
        end
        if (!busy) begin
            if (cfg_req) begin
                busy       <= 1'b1;
                mode_read  <= 1'b0;
                pc         <= '0;
                tail       <= 1'b0;
                failed     <= 1'b0;
                nack_hit   <= 1'b0;
                configured <= 1'b0;
                valid      <= 1'b0;
                nack       <= 1'b0;
                mx         <= '0;
                mn         <= '0;
                samples    <= '0;
                thigh_s    <= thigh;
                tlow_s     <= tlow;
                tmr_run    <= 1'b1;
                timer      <= '0;
                due        <= 1'b0;
            end else if (configured && due) begin
                busy      <= 1'b1;
                mode_read <= 1'b1;
                pc        <= '0;
                tail      <= 1'b0;
                failed    <= 1'b0;
                nack_hit  <= 1'b0;
                due       <= 1'b0;
            end
        end else begin
            if (ack_ev && ack_n) nack_hit <= 1'b1;
            if (hs) begin
                xpc      <= pc;
                nack_hit <= 1'b0;
                if (nack_hit) begin
                    failed <= 1'b1;
                    tail   <= 1'b1;
                end else begin
                    pc <= pc + 5'd1;
                    if (t_last) tail <= 1'b1;
                end
            end
            if (done && mode_read) begin
                if (xpc == 5'd5) hi_b <= rdata;
                if (xpc == 5'd6) lo_b <= rdata;
            end
            if (done && tail) begin
                busy <= 1'b0;
                if (failed) begin
                    nack <= 1'b1;
                    if (!mode_read) tmr_run <= 1'b0;   // a failed configure leaves the design unconfigured
                end else if (!mode_read) begin
                    configured <= 1'b1;
                    due        <= 1'b0;
                end else begin
                    temp    <= val;
                    valid   <= 1'b1;
                    samples <= samples + 32'd1;
                    if (samples == 32'd0) begin
                        mx <= val;
                        mn <= val;
                    end else begin
                        if (val > mx) mx <= val;
                        if (val < mn) mn <= val;
                    end
                end
            end
        end
        if (rst) begin
            busy       <= 1'b0;
            configured <= 1'b0;
            valid      <= 1'b0;
            nack       <= 1'b0;
            due        <= 1'b0;
            tail       <= 1'b0;
            nack_hit   <= 1'b0;
            tmr_run    <= 1'b0;
            timer      <= '0;
            temp       <= '0;
            mx         <= '0;
            mn         <= '0;
            samples    <= '0;
        end
    end
endmodule
