// CRC-32 engine core: registers, 4-byte parallel CRC, counters, heartbeat. No vendor primitive.
module p3_crc_engine_core #(
    parameter logic [31:0] DESIGN_ID = 32'd546504705,
    parameter int TAIL_LEN_BITS = 2,
    parameter int HEARTBEAT_DIV_BITS = 26
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    input  logic [31:0] build_word,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam logic [9:0] A_ID = 10'h000, A_BUILD = 10'h001, A_SCRATCH = 10'h002, A_CTRL = 10'h004,
                           A_PUSH4 = 10'h005, A_PUSHN = 10'h006, A_TAIL = 10'h007, A_CRC = 10'h008,
                           A_BCNT = 10'h009, A_BUSY = 10'h00A;

    assign sfp_tx_disable = 1'b1;

    // Only h_addr[11:2] decodes the aligned word registers.
    logic [9:0] word;
    assign word = h_addr[11:2];

    logic [31:0] state, scratch, bcnt, busy;
    logic [1:0]  tail;
    logic [HEARTBEAT_DIV_BITS-1:0] hb;

    function automatic logic [31:0] fold(input logic [31:0] s_in, input logic [31:0] w, input int nbytes);
        logic [31:0] s;
        s = s_in;
        for (int i = 0; i < 4; i++) begin
            if (i < nbytes) begin
                s = s ^ {24'd0, w[8*i +: 8]};
                for (int k = 0; k < 8; k++) s = s[0] ? ((s >> 1) ^ 32'hEDB88320) : (s >> 1);
            end
        end
        return s;
    endfunction

    logic        we_init, we_push4, we_pushn;
    logic [31:0] st_pushn;
    logic [31:0] st_push4;
    logic [31:0] cnt_n;

    assign we_init  = h_we && (word == A_CTRL) && h_wdata[0];
    assign we_push4 = h_we && (word == A_PUSH4);
    assign we_pushn = h_we && (word == A_PUSHN) && (tail != 2'd0);
    assign st_push4 = fold(state, h_wdata, 4);

    always_comb begin
        case (tail)
            2'd1:    st_pushn = fold(state, h_wdata, 1);
            2'd2:    st_pushn = fold(state, h_wdata, 2);
            2'd3:    st_pushn = fold(state, h_wdata, 3);
            default: st_pushn = state;
        endcase
        cnt_n = {30'd0, tail};
    end

    logic [31:0] rd_mux;
    always_comb begin
        case (word)
            A_ID:      rd_mux = DESIGN_ID;
            A_BUILD:   rd_mux = build_word;
            A_SCRATCH: rd_mux = scratch;
            A_TAIL:    rd_mux = {30'd0, tail};
            A_CRC:     rd_mux = state ^ 32'hFFFFFFFF;
            A_BCNT:    rd_mux = bcnt;
            A_BUSY:    rd_mux = busy;
            default:   rd_mux = 32'd0;   // CTRL, PUSH4, PUSH_N (WO) and unmapped read 0
        endcase
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            state   <= 32'hFFFFFFFF;
            scratch <= 32'd0;
            tail    <= 2'd0;
            bcnt    <= 32'd0;
            busy    <= 32'd0;
            h_rdata <= 32'd0;
            hb      <= '0;
        end else begin
            hb <= hb + 1'b1;
            // Read samples the registers before this clock's push (push of same clock excluded).
            if (h_re) h_rdata <= rd_mux;
            if (h_we && word == A_SCRATCH) scratch <= h_wdata;
            if (h_we && word == A_TAIL)    tail    <= h_wdata[1:0];
            if (we_init) begin               // INIT wins over a push in the same clock
                state <= 32'hFFFFFFFF;
                bcnt  <= 32'd0;
                busy  <= 32'd0;
            end else if (we_push4) begin
                state <= st_push4;
                bcnt  <= bcnt + 32'd4;
                busy  <= busy + 32'd1;
            end else if (we_pushn) begin
                state <= st_pushn;
                bcnt  <= bcnt + cnt_n;
                busy  <= busy + 32'd1;
            end
        end
    end

    assign led = {1'b1, hb[HEARTBEAT_DIV_BITS-1]};

    /* verilator lint_off UNUSEDSIGNAL */
    logic unused_ok;
    assign unused_ok = &{1'b0, h_addr[1:0], TAIL_LEN_BITS[0]};
    /* verilator lint_on UNUSEDSIGNAL */
endmodule
