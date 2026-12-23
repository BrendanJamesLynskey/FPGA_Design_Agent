// i2c_byte_engine: byte-command I2C master (START, repeated START, WRITE, READ, STOP).
// A command is a short list of steps (scl_released, sda_released, length). A step ends after its length in
// clocks; on a step that releases SCL the count runs only while the synchronised SCL input reads high
// (clock stretching, no timeout). The lines are only ever driven low (scl_low / sda_low) or released.
module i2c_byte_engine #(
    parameter int QUARTER = 250
) (
    input  logic       clk,
    input  logic       rst,
    input  logic       cmd_valid,
    input  logic [2:0] cmd_op,      // 1 START, 2 WRITE, 3 READ, 4 STOP
    input  logic [7:0] cmd_data,
    input  logic       cmd_nack,    // READ answers NACK
    input  logic       scl_in,      // synchronised bus levels
    input  logic       sda_in,
    output logic       scl_low,     // registered drive-low requests (packed in the output buffer's IOB by design.xdc)
    output logic       sda_low,
    output logic       busy,
    output logic       nack,
    output logic       owned,
    output logic [7:0] rxdata
);
    // LAT: clocks between the SCL release request and the synchronised SCL input first reading high
    // (output register 1 + two synchroniser flops); a step that releases SCL after a low step is shortened by
    // LAT so the SCL high time on the bus is exactly the nominal length, with or without stretching.
    localparam logic [16:0] LAT     = 17'd3;
    localparam logic [16:0] Q_M1    = 17'(QUARTER - 1);
    localparam logic [16:0] Q2_M1   = 17'(2 * QUARTER - 1);
    localparam logic [16:0] Q_M1_C  = Q_M1 - LAT;
    localparam logic [16:0] Q2_M1_C = Q2_M1 - LAT;

    logic [2:0]  op;
    logic [4:0]  idx;
    logic [16:0] cnt;
    logic [7:0]  data;
    logic        nk;
    logic [7:0]  shift;
    logic        hold_scl_low, hold_sda_low, busy_d;
    logic        prev_rel;   // the previous step released SCL

    // ---- step description (combinational from op / idx) ----
    logic       scl_rel, sda_rel, long_step, last, act_own, act_ack, act_rx;
    logic [3:0] bitn;
    assign bitn = idx[4:1];

    always_comb begin
        scl_rel   = 1'b1;
        sda_rel   = 1'b1;
        long_step = 1'b0;
        last      = 1'b0;
        act_own   = 1'b0;
        act_ack   = 1'b0;
        act_rx    = 1'b0;
        case (op)
            3'd1: begin   // START / repeated START
                case (idx[1:0])
                    2'd0:    begin scl_rel = 1'b0; sda_rel = 1'b1; end
                    2'd1:    begin scl_rel = 1'b1; sda_rel = 1'b1; end
                    2'd2:    begin scl_rel = 1'b1; sda_rel = 1'b0; end
                    default: begin scl_rel = 1'b0; sda_rel = 1'b0; act_own = 1'b1; last = 1'b1; end
                endcase
            end
            3'd2: begin   // WRITE
                long_step = 1'b1;
                scl_rel   = idx[0];
                sda_rel   = (bitn == 4'd8) ? 1'b1 : data[~bitn[2:0]];
                act_ack   = (idx == 5'd17);
                last      = (idx == 5'd17);
            end
            3'd3: begin   // READ
                long_step = 1'b1;
                scl_rel   = idx[0];
                sda_rel   = (bitn == 4'd8) ? nk : 1'b1;
                act_rx    = idx[0] && (bitn != 4'd8);
                last      = (idx == 5'd17);
            end
            default: begin // STOP
                case (idx[1:0])
                    2'd0:    begin scl_rel = 1'b0; sda_rel = 1'b0; end
                    2'd1:    begin scl_rel = 1'b1; sda_rel = 1'b0; end
                    default: begin scl_rel = 1'b1; sda_rel = 1'b1; act_own = 1'b1; last = 1'b1; end
                endcase
            end
        endcase
    end

    logic count_en, step_end, comp;
    logic [16:0] target;
    assign comp     = scl_rel && !prev_rel;   // SCL rises in this step: the input lags the release by LAT
    assign target   = long_step ? (comp ? Q2_M1_C : Q2_M1) : (comp ? Q_M1_C : Q_M1);
    assign count_en = !scl_rel || scl_in;
    assign step_end = busy && count_en && (cnt == target);

    wire accept = cmd_valid && !busy && (cmd_op >= 3'd1) && (cmd_op <= 3'd4);

    always_ff @(posedge clk) begin
        if (rst) begin
            busy         <= 1'b0;
            busy_d       <= 1'b0;
            op           <= 3'd0;
            idx          <= 5'd0;
            cnt          <= 17'd0;
            data         <= 8'd0;
            nk           <= 1'b0;
            shift        <= 8'd0;
            nack         <= 1'b0;
            owned        <= 1'b0;
            rxdata       <= 8'd0;
            hold_scl_low <= 1'b0;
            hold_sda_low <= 1'b0;
            scl_low      <= 1'b0;
            sda_low      <= 1'b0;
            prev_rel     <= 1'b1;
        end else begin
            busy_d  <= busy;
            // registered line drive: step levels while busy, held levels otherwise.
            // After a byte command SDA keeps its last level one clock after SCL falls, then releases
            // (never SDA rising while SCL is still high).
            scl_low <= busy ? !scl_rel : hold_scl_low;
            sda_low <= busy ? !sda_rel : (hold_sda_low || (busy_d && sda_low));

            if (accept) begin
                busy  <= 1'b1;
                op    <= cmd_op;
                // a START while the bus is owned is a repeated START (starts at step 0), else step 1
                idx   <= (cmd_op == 3'd1 && !owned) ? 5'd1 : 5'd0;
                cnt   <= 17'd0;
                data  <= cmd_data;
                nk    <= cmd_nack;
                shift <= 8'd0;
                // the bus is idle-released before a fresh START; after a byte command SCL is held low
                prev_rel <= (cmd_op == 3'd1 && !owned);
            end else if (busy && count_en) begin
                if (step_end) begin
                    cnt      <= 17'd0;
                    prev_rel <= scl_rel;
                    if (act_own) owned <= (op == 3'd1);
                    if (act_ack) nack  <= sda_in;
                    if (act_rx)  shift <= {shift[6:0], sda_in};
                    if (last) begin
                        busy <= 1'b0;
                        if (op == 3'd3) rxdata <= shift;
                        if (op == 3'd2 || op == 3'd3) begin
                            // byte commands end with SCL low, SDA released
                            hold_scl_low <= 1'b1;
                            hold_sda_low <= 1'b0;
                        end else begin
                            hold_scl_low <= !scl_rel;
                            hold_sda_low <= !sda_rel;
                        end
                    end else begin
                        idx <= idx + 5'd1;
                    end
                end else begin
                    cnt <= cnt + 17'd1;
                end
            end
        end
    end
endmodule
