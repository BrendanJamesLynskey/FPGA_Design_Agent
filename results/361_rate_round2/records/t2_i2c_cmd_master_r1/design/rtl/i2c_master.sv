// i2c_master: byte-command engine. Each operation is a list of steps of QUARTER clocks; a step has an SCL level
// (1 = released) and an SDA level (1 = released). A step that releases SCL waits until SCL reads high before it counts
// (clock stretching, no limit). Pins are only driven low or released.
module i2c_master #(
    parameter int QUARTER = 250
) (
    input  logic        clk,
    input  logic        rst,       // synchronous, active high
    input  logic        cmd_valid,
    input  logic [16:0] cmd_data,
    input  logic        scl_in,
    input  logic        sda_in,
    output logic        scl_lo,
    output logic        sda_lo,
    output logic        busy,
    output logic        nack,
    output logic        owned,
    output logic [7:0]  rxdata
);
    localparam logic [15:0] QM1 = 16'(QUARTER - 1);
    localparam logic [2:0] OP_START = 3'd1, OP_WRITE = 3'd2, OP_READ = 3'd3, OP_STOP = 3'd4;

    logic [2:0]  op;
    logic [5:0]  idx;
    logic [15:0] cnt;
    logic [1:0]  settle;
    logic [7:0]  wdat;
    logic [7:0]  shift;
    logic        rd_nack;

    logic [4:0]  unused_cmd_mid;
    assign unused_cmd_mid = cmd_data[7:3];

    // step table
    logic st_scl, st_sda, last, smp_nack, smp_rd;
    always_comb begin
        st_scl = 1'b1; st_sda = 1'b1; last = 1'b0; smp_nack = 1'b0; smp_rd = 1'b0;
        case (op)
            OP_START: begin
                case (idx[1:0])
                    2'd0:    begin st_scl = 1'b0; st_sda = 1'b1; end
                    2'd1:    begin st_scl = 1'b1; st_sda = 1'b1; end
                    2'd2:    begin st_scl = 1'b1; st_sda = 1'b0; end
                    default: begin st_scl = 1'b0; st_sda = 1'b0; end
                endcase
                last = (idx[1:0] == 2'd3);
            end
            OP_STOP: begin
                case (idx[1:0])
                    2'd0:    begin st_scl = 1'b0; st_sda = 1'b0; end
                    2'd1:    begin st_scl = 1'b1; st_sda = 1'b0; end
                    default: begin st_scl = 1'b1; st_sda = 1'b1; end
                endcase
                last = (idx[1:0] == 2'd2);
            end
            OP_WRITE, OP_READ: begin
                st_scl = idx[1];
                if (!idx[5]) begin
                    st_sda = (op == OP_WRITE) ? wdat[~idx[4:2]] : 1'b1;   // MSB first
                    smp_rd = (op == OP_READ) && (idx[1:0] == 2'd3);
                end else begin
                    st_sda = (op == OP_WRITE) ? 1'b1 : rd_nack;           // ninth bit
                    smp_nack = (op == OP_WRITE) && (idx[1:0] == 2'd3);
                end
                last = (idx == 6'd35);
            end
            default: begin end
        endcase
    end

    wire hold      = st_scl && !scl_in && (settle == 2'd0);
    wire step_done = busy && !hold && (cnt == QM1);
    wire op_ok     = (cmd_data[2:0] == OP_START) ||
                     (owned && (cmd_data[2:0] == OP_WRITE || cmd_data[2:0] == OP_READ || cmd_data[2:0] == OP_STOP));
    wire accept    = cmd_valid && !busy && op_ok;   // ignored while BUSY or when the bus is not owned

    always_ff @(posedge clk) begin
        if (rst) begin
            busy   <= 1'b0;
            nack   <= 1'b0;
            owned  <= 1'b0;
            rxdata <= 8'd0;
            scl_lo <= 1'b0;
            sda_lo <= 1'b0;
        end else begin
            if (accept) begin
                busy <= 1'b1;
            end else if (busy) begin
                if (step_done && last) begin
                    busy <= 1'b0;
                    if (op == OP_START) owned <= 1'b1;
                    if (op == OP_STOP)  owned <= 1'b0;
                    if (op == OP_READ)  rxdata <= shift;
                end
                if (step_done && smp_nack) nack <= sda_in;   // SDA high in the ninth bit = NACK
            end
            // pins: follow the step; after a byte SCL is left low, after STOP both released
            if (busy) begin
                if (step_done && last) begin
                    if (op == OP_WRITE || op == OP_READ) scl_lo <= 1'b1;
                end else begin
                    scl_lo <= !st_scl;
                    sda_lo <= !st_sda;
                end
            end
        end
    end

    // datapath (no reset needed: only used while busy)
    always_ff @(posedge clk) begin
        if (accept) begin
            op      <= cmd_data[2:0];
            wdat    <= cmd_data[15:8];
            rd_nack <= cmd_data[16];
            idx     <= (cmd_data[2:0] == OP_START && !owned) ? 6'd1 : 6'd0;
            cnt     <= 16'd0;
            settle  <= 2'd0;
            shift   <= 8'd0;
        end else if (busy) begin
            if (settle != 2'd0) settle <= settle - 2'd1;
            if (step_done) begin
                cnt <= 16'd0;
                if (smp_rd) shift <= {shift[6:0], sda_in};
                if (!last) idx <= idx + 6'd1;
                // the pin was low: allow the release to reach the synchroniser before SCL is judged
                settle <= st_scl ? 2'd0 : 2'd3;
            end else if (!hold) begin
                cnt <= cnt + 16'd1;
            end
        end
    end
endmodule
