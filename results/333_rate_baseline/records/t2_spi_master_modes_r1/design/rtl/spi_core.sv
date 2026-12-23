// spi_core.sv: SPI master engine. Cycle behaviour follows model.py.
// States: IDLE, SETUP (CS low, wait DIV to first edge), EDGES (2*W edges), HOLD (CS hold, DIV).
module spi_core (
    input  logic        clk,
    input  logic        rst,         // active high, synchronous
    input  logic        start,       // one-cycle pulse: accepted TXDATA write
    input  logic [15:0] start_data,  // TXDATA value written
    input  logic [5:0]  ctrl,        // live CTRL register
    input  logic [15:0] div,         // live DIV register
    input  logic        miso_sync,   // JB3 already synchronised
    output logic        busy,
    output logic        done_set,    // one-cycle pulse at end of frame
    output logic [15:0] rx_data,
    output logic        cs_n,
    output logic        mosi,
    output logic        sclk
);
    typedef enum logic [1:0] {S_IDLE, S_SETUP, S_EDGES, S_HOLD} state_t;
    state_t state;

    logic        pending;
    logic [4:0]  f_ctrl;     // {LOOP, W16, LSB, CPHA, CPOL} taken at frame start
    logic [15:0] f_div;
    logic [15:0] f_tx;
    logic [15:0] cnt;
    logic [4:0]  k;          // index of the last SCLK edge made in this frame
    logic [15:0] sh_rx;
    logic        cpol_q;     // CTRL.CPOL one clock ago, to see a CPOL write

    logic f_cpol, f_cpha, f_lsb, f_w16, f_loop;
    assign f_cpol = f_ctrl[0];
    assign f_cpha = f_ctrl[1];
    assign f_lsb  = f_ctrl[2];
    assign f_w16  = f_ctrl[3];
    assign f_loop = f_ctrl[4];

    logic [3:0] width;       // frame width modulo 16 (16 -> 0)
    assign width = f_w16 ? 4'd0 : 4'd8;

    logic miso;
    assign miso = f_loop ? mosi : miso_sync;

    // transmit bit number i (0 = first sent); w is the width modulo 16
    function automatic logic pick(input logic [15:0] d, input logic lsb,
                                  input logic [3:0] w, input logic [3:0] i);
        logic [3:0] idx;
        idx = lsb ? i : (w - 4'd1 - i);
        pick = d[idx];
    endfunction

    logic tick;             // counter expires this cycle
    assign tick = (cnt == 16'd1);

    logic [4:0] e;          // index of the edge made this cycle
    logic [3:0] ei;         // bit number of that edge, e/2
    logic [4:0] last_e;     // index of the final edge
    assign e      = (state == S_SETUP) ? 5'd0 : (k + 5'd1);
    assign ei     = e[4:1];
    assign last_e = {width, 1'b0} - 5'd1;

    logic next_in_frame;    // bit ei+1 exists
    assign next_in_frame = f_w16 ? (ei != 4'd15) : (ei != 4'd7);

    always_ff @(posedge clk) begin
        done_set <= 1'b0;
        cpol_q   <= ctrl[0];
        if (rst) begin
            state   <= S_IDLE;
            pending <= 1'b0;
            busy    <= 1'b0;
            cs_n    <= 1'b1;
            sclk    <= 1'b0;
            mosi    <= 1'b0;
            rx_data <= 16'd0;
            f_ctrl  <= 5'd0;
            f_div   <= 16'd0;
            f_tx    <= 16'd0;
            cnt     <= 16'd0;
            k       <= 5'd0;
            sh_rx   <= 16'd0;
            cpol_q  <= 1'b0;
        end else begin
            if (start) begin
                busy    <= 1'b1;
                pending <= 1'b1;
                f_ctrl  <= {ctrl[5], ctrl[3:0]};
                f_div   <= div;
                f_tx    <= start_data;
                // SCLK goes to the frame's idle level one clock before CS falls,
                // so a slave never sees an SCLK edge while CS is low before the first edge.
                sclk    <= ctrl[0];
            end
            case (state)
                S_IDLE: begin
                    if (pending) begin
                        pending <= 1'b0;
                        sclk    <= f_cpol;
                        if (cs_n) begin
                            cs_n <= 1'b0;
                            cnt  <= f_div;
                        end else begin
                            cnt  <= 16'd1;   // CS already low (CS_HOLD): no extra setup
                        end
                        state <= S_SETUP;
                        sh_rx <= 16'd0;
                        if (!f_cpha) mosi <= pick(f_tx, f_lsb, width, 4'd0);
                    end else begin
                        // A CPOL write while idle moves the SCLK idle level at once (spec: JB4
                        // idles at the CPOL level); a write during a frame does not (frame keeps its CPOL).
                        if (ctrl[0] != cpol_q) sclk <= ctrl[0];
                        if (!cs_n && !ctrl[4])
                            cs_n <= 1'b1;    // CS_HOLD cleared while idle (live CTRL)
                    end
                end
                S_SETUP, S_EDGES: begin
                    if (!tick) begin
                        cnt <= cnt - 16'd1;
                    end else begin
                        cnt  <= f_div;
                        sclk <= ~sclk;
                        k    <= e;
                        if (!f_cpha) begin
                            if (!e[0]) begin
                                if (f_lsb) sh_rx[ei] <= miso;
                                else       sh_rx <= {sh_rx[14:0], miso};
                            end else if (next_in_frame) begin
                                mosi <= pick(f_tx, f_lsb, width, ei + 4'd1);
                            end
                        end else begin
                            if (!e[0]) begin
                                mosi <= pick(f_tx, f_lsb, width, ei);
                            end else begin
                                if (f_lsb) sh_rx[ei] <= miso;
                                else       sh_rx <= {sh_rx[14:0], miso};
                            end
                        end
                        if (e == last_e) state <= S_HOLD;
                        else             state <= S_EDGES;
                    end
                end
                S_HOLD: begin
                    if (!tick) begin
                        cnt <= cnt - 16'd1;
                    end else begin
                        if (!ctrl[4]) cs_n <= 1'b1;  // CS_HOLD is live, not latched
                        rx_data  <= f_w16 ? sh_rx : {8'd0, sh_rx[7:0]};
                        busy     <= 1'b0;
                        done_set <= 1'b1;
                        state    <= S_IDLE;
                    end
                end
                default: state <= S_IDLE;
            endcase
        end
    end
endmodule
