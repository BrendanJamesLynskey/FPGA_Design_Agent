// p3_crc_engine_core: register core, CRC-32 (zlib) engine taking 4 bytes per clock.
// Register port in the clk domain: h_we/h_re pulses, byte addresses, write effective the clock after h_we,
// h_rdata valid 2 clocks after h_re and held until the next h_re.
module p3_crc_engine_core #(
    parameter logic [31:0] DESIGN_ID = 32'h20930001,
    parameter logic [31:0] CRC_INIT  = 32'hFFFFFFFF,
    parameter logic [31:0] CRC_XOROUT = 32'hFFFFFFFF
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    input  logic [31:0] usr_access,
    output logic [1:0]  led
);
    localparam logic [11:0] A_ID = 12'h000, A_BUILD = 12'h004, A_SCRATCH = 12'h008, A_CTRL = 12'h010,
                            A_PUSH4 = 12'h014, A_PUSHN = 12'h018, A_TAIL = 12'h01C, A_CRC = 12'h020,
                            A_BCNT = 12'h024, A_BUSY = 12'h028;
    localparam logic [31:0] RPOLY = 32'hEDB88320;   // reflected 0x04C11DB7

    function automatic logic [31:0] crc_byte(input logic [31:0] c, input logic [7:0] b);
        logic [31:0] x;
        x = {c[31:8], c[7:0] ^ b};
        for (int i = 0; i < 8; i++) x = x[0] ? ((x >> 1) ^ RPOLY) : (x >> 1);
        return x;
    endfunction

    // stage 1: capture of the bus strobes
    logic        w_v, r_v;
    logic [11:0] w_addr, r_addr;
    logic [31:0] w_data;

    logic [31:0] crc_state, scratch, bcnt, busy;
    logic [1:0]  tail;
    logic        led1;

    // combinational CRC trees from crc_state
    logic [31:0] c1, c2, c3, c4, c_n;
    always_comb begin
        c1 = crc_byte(crc_state, w_data[7:0]);
        c2 = crc_byte(c1, w_data[15:8]);
        c3 = crc_byte(c2, w_data[23:16]);
        c4 = crc_byte(c3, w_data[31:24]);
        case (tail)
            2'd1:    c_n = c1;
            2'd2:    c_n = c2;
            2'd3:    c_n = c3;
            default: c_n = crc_state;
        endcase
    end

    logic is_init, is_push4, is_pushn;
    always_comb begin
        is_init  = w_v && (w_addr == A_CTRL)  && w_data[0];
        is_push4 = w_v && (w_addr == A_PUSH4);
        is_pushn = w_v && (w_addr == A_PUSHN);
    end

    // read mux on the state before this clock's write is applied
    logic [31:0] rmux;
    always_comb begin
        case (r_addr)
            A_ID:      rmux = DESIGN_ID;
            A_BUILD:   rmux = usr_access;
            A_SCRATCH: rmux = scratch;
            A_TAIL:    rmux = {30'd0, tail};
            A_CRC:     rmux = crc_state ^ CRC_XOROUT;
            A_BCNT:    rmux = bcnt;
            A_BUSY:    rmux = busy;
            default:   rmux = 32'd0;   // CTRL, PUSH4, PUSH_N and unmapped read 0
        endcase
    end

    always_ff @(posedge clk) begin
        w_v <= h_we; r_v <= h_re;
        if (h_we) begin w_addr <= h_addr; w_data <= h_wdata; end
        if (h_re) r_addr <= h_addr;
        if (rst) begin
            w_v <= 1'b0; r_v <= 1'b0;
            crc_state <= CRC_INIT; scratch <= '0; bcnt <= '0; busy <= '0; tail <= '0;
            led1 <= 1'b0; h_rdata <= '0;
        end else begin
            if (r_v) h_rdata <= rmux;
            if (is_init) begin   // INIT wins over any push (one write port: a push cannot coincide)
                crc_state <= CRC_INIT; bcnt <= '0; busy <= '0;
            end else if (is_push4) begin
                crc_state <= c4; bcnt <= bcnt + 32'd4; busy <= busy + 32'd1; led1 <= ~led1;
            end else if (is_pushn) begin
                led1 <= ~led1;  // reading: toggles on PUSH_N with N=0 too ("push seen")
                if (tail != 2'd0) begin
                    crc_state <= c_n; bcnt <= bcnt + {30'd0, tail}; busy <= busy + 32'd1;
                end
            end
            if (w_v && w_addr == A_SCRATCH) scratch <= w_data;
            if (w_v && w_addr == A_TAIL)    tail <= w_data[1:0];
        end
    end

    assign led = {led1, 1'b1};
endmodule
