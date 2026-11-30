// p3_crc_engine_core: register core with a reflected CRC-32 engine folding 4 bytes per clock.
module p3_crc_engine_core #(
    parameter logic [31:0] DESIGN_ID = 32'h20930001,
    parameter logic [31:0] CRC_RPOLY = 32'hEDB88320,
    parameter logic [31:0] CRC_INIT  = 32'hFFFFFFFF
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    input  logic [31:0] build,
    output logic [1:0]  led
);
    localparam logic [11:0] A_ID = 12'd0, A_BUILD = 12'd4, A_SCR = 12'd8, A_CTRL = 12'd16,
                            A_PUSH4 = 12'd20, A_PUSHN = 12'd24, A_TAIL = 12'd28, A_CRC = 12'd32,
                            A_BCNT = 12'd36, A_BUSY = 12'd40;

    logic [31:0] state, scratch, bcnt, busy;
    logic [1:0]  tail;
    logic        seen;

    // Fold n bytes (0..4) of word w into s, bits 7:0 first.
    function automatic logic [31:0] fold(input logic [31:0] s, input logic [31:0] w, input logic [2:0] n);
        logic [31:0] r;
        r = s;
        for (int i = 0; i < 4; i++) begin
            if (3'(i) < n) begin
                r = r ^ {24'd0, w[8*i +: 8]};
                for (int b = 0; b < 8; b++) r = r[0] ? ((r >> 1) ^ CRC_RPOLY) : (r >> 1);
            end
        end
        return r;
    endfunction

    logic       do_init, do_push;
    logic [2:0] nbytes;
    logic [31:0] state_nx;

    always_comb begin
        do_init = h_we && (h_addr == A_CTRL) && h_wdata[0];
        nbytes  = 3'd0;
        if (h_we && h_addr == A_PUSH4) nbytes = 3'd4;
        else if (h_we && h_addr == A_PUSHN) nbytes = {1'b0, tail};
        do_push = (nbytes != 3'd0);
        state_nx = fold(state, h_wdata, nbytes);
    end

    logic [31:0] rd_mux;
    always_comb begin
        case (h_addr)
            A_ID:    rd_mux = DESIGN_ID;
            A_BUILD: rd_mux = build;
            A_SCR:   rd_mux = scratch;
            A_TAIL:  rd_mux = {30'd0, tail};
            A_CRC:   rd_mux = state ^ 32'hFFFFFFFF;
            A_BCNT:  rd_mux = bcnt;
            A_BUSY:  rd_mux = busy;
            default: rd_mux = 32'd0;
        endcase
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            state <= CRC_INIT; scratch <= 32'd0; bcnt <= 32'd0; busy <= 32'd0;
            tail <= 2'd0; seen <= 1'b0; h_rdata <= 32'd0;
        end else begin
            // Read sees the state before a write in the same clock (we and re never coincide).
            if (h_re) h_rdata <= rd_mux;
            if (h_we && h_addr == A_SCR)  scratch <= h_wdata;
            if (h_we && h_addr == A_TAIL) tail <= h_wdata[1:0];
            if (do_init) begin
                state <= CRC_INIT; bcnt <= 32'd0; busy <= 32'd0; seen <= 1'b0;
            end else if (do_push) begin
                state <= state_nx;
                bcnt  <= bcnt + {29'd0, nbytes};
                busy  <= busy + 32'd1;
                seen  <= 1'b1;
            end
        end
    end

    assign led = {seen, 1'b1};
endmodule
