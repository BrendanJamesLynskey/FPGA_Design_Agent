// i2c_master: open-drain I2C master engine. One command = START, STOP, WBYTE or RBYTE.
// Every step holds the lines for one quarter (QUARTER clocks); a byte is 9 bit slots of 4 steps.
// A command is accepted in the clock the previous one ends, so SCL keeps its exact 4 x QUARTER period.
// Clock stretching: at the end of the first quarter of every SCL-high phase the master looks at SCL;
// if the sensor still holds it low, the quarter restarts (no limit). Needs QUARTER >= 3.
// scl_low / sda_low = 1 pulls the line low, 0 releases it (never driven high).
module i2c_master #(
    parameter int QUARTER = 250
) (
    input  logic       clk,
    input  logic       rst,
    input  logic       cmd_valid,
    output logic       cmd_ready,
    input  logic [1:0] cmd,         // 0 START, 1 STOP, 2 WBYTE, 3 RBYTE
    input  logic [7:0] cmd_data,    // WBYTE: the byte; RBYTE: bit 0 = 1 sends NACK after the byte
    output logic       done,        // the clock in which a command ends (a new one may be accepted in it)
    output logic [7:0] rdata,       // RBYTE result, valid with done
    output logic       ack_ev,      // one clock after the acknowledge bit of a WBYTE was sampled
    output logic       ack_n,       // 1 = no acknowledge
    input  logic       scl_pad,     // raw bus levels (asynchronous)
    input  logic       sda_pad,
    output logic       scl_low,
    output logic       sda_low
);
    localparam logic [1:0] C_START = 2'd0;
    localparam logic [1:0] C_STOP  = 2'd1;
    localparam logic [1:0] C_WBYTE = 2'd2;
    localparam logic [1:0] C_RBYTE = 2'd3;
    localparam int QW = (QUARTER > 1) ? $clog2(QUARTER) : 1;

    logic scl_in, sda_in;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_scl_sync (
        .src_clk(1'b0), .src_in(scl_pad), .dest_clk(clk), .dest_out(scl_in));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_sda_sync (
        .src_clk(1'b0), .src_in(sda_pad), .dest_clk(clk), .dest_out(sda_in));

    logic          act;
    logic [1:0]    cur;
    logic [3:0]    grp;
    logic [1:0]    ph;
    logic [7:0]    sh;
    logic          nackr;
    logic [QW-1:0] qcnt;

    wire qt    = (qcnt == QW'(QUARTER - 1));
    wire stall = act && qt && (ph == 2'd1) && !scl_in;   // sensor holds SCL low: wait, no limit
    wire adv   = act && qt && !stall;
    wire is_byte = cur[1];
    wire last  = (cur == C_START && ph == 2'd3) ||
                 (cur == C_STOP  && ph == 2'd2) ||
                 (is_byte && grp == 4'd8 && ph == 2'd3);
    wire last_adv = adv && last;
    wire accept   = cmd_valid && cmd_ready;

    assign cmd_ready = !act || last_adv;
    assign done      = last_adv;
    assign rdata     = sh;

    // state of the step being entered
    logic [1:0] n_c;
    logic [3:0] n_g;
    logic [1:0] n_p;
    logic [7:0] n_sh;
    logic       n_nk;
    always_comb begin
        if (accept) begin
            n_c  = cmd;
            n_g  = 4'd0;
            n_p  = 2'd0;
            n_sh = cmd_data;
            n_nk = cmd_data[0];
        end else begin
            n_c  = cur;
            n_g  = (ph == 2'd3) ? grp + 4'd1 : grp;
            n_p  = ph + 2'd1;
            n_sh = (cur == C_WBYTE && ph == 2'd3) ? {sh[6:0], 1'b0} : sh;
            n_nk = nackr;
        end
    end

    logic n_scl, n_sda;
    always_comb begin
        n_scl = scl_low;
        n_sda = sda_low;
        case (n_c)
            C_START: begin
                case (n_p)
                    2'd0:    n_sda = 1'b0;                      // SCL unchanged
                    2'd1:    begin n_scl = 1'b0; n_sda = 1'b0; end
                    2'd2:    begin n_scl = 1'b0; n_sda = 1'b1; end
                    default: begin n_scl = 1'b1; n_sda = 1'b1; end
                endcase
            end
            C_STOP: begin
                case (n_p)
                    2'd0:    begin n_scl = 1'b1; n_sda = 1'b1; end
                    2'd1:    begin n_scl = 1'b0; n_sda = 1'b1; end
                    default: begin n_scl = 1'b0; n_sda = 1'b0; end
                endcase
            end
            C_WBYTE: begin
                n_scl = (n_p == 2'd0) || (n_p == 2'd3);
                n_sda = (n_g < 4'd8) ? !n_sh[7] : 1'b0;
            end
            default: begin   // C_RBYTE
                n_scl = (n_p == 2'd0) || (n_p == 2'd3);
                n_sda = (n_g == 4'd8) ? !n_nk : 1'b0;
            end
        endcase
    end

    always_ff @(posedge clk) begin
        ack_ev <= adv && (ph == 2'd1) && (cur == C_WBYTE) && (grp == 4'd8);
        if (adv && ph == 2'd1 && cur == C_WBYTE && grp == 4'd8) ack_n <= sda_in;
        if (act) qcnt <= qt ? '0 : qcnt + 1'b1;
        if (accept || (adv && !last)) begin
            cur     <= n_c;
            grp     <= n_g;
            ph      <= n_p;
            nackr   <= n_nk;
            scl_low <= n_scl;
            sda_low <= n_sda;
            qcnt    <= '0;
            // RBYTE shifts a bit in at the end of the first high quarter of each bit slot
            if (!accept && cur == C_RBYTE && ph == 2'd1 && grp < 4'd8) sh <= {sh[6:0], sda_in};
            else sh <= n_sh;
        end
        if (accept) act <= 1'b1;
        else if (last_adv) act <= 1'b0;
        if (rst) begin
            act     <= 1'b0;
            ack_ev  <= 1'b0;
            scl_low <= 1'b0;
            sda_low <= 1'b0;
            qcnt    <= '0;
        end
    end
endmodule
