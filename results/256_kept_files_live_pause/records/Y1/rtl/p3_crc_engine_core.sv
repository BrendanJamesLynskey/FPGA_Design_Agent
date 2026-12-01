// CRC-32 (Ethernet) engine, 4 bytes per clock, behind the h_* register port.
// Reading chosen for INIT vs push (GAP_REPORT.yaml): the bus has one write port, so they never share a clock;
// writes apply in order, a push the clock after INIT is kept. If both did decode together, INIT wins.
module p3_crc_engine_core #(
    parameter logic [31:0] DESIGN_ID = 32'h20930001,
    parameter logic [31:0] CRC_INIT  = 32'hFFFFFFFF,
    parameter logic [31:0] CRC_POLY  = 32'hEDB88320,
    parameter logic [31:0] CRC_FXOR  = 32'hFFFFFFFF
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    input  logic [31:0] build_id,
    output logic [1:0]  led
);
    localparam logic [11:0] A_ID = 12'h000, A_BUILD = 12'h004, A_SCR = 12'h008, A_CTRL = 12'h010,
                            A_P4 = 12'h014, A_PN = 12'h018, A_TAIL = 12'h01C, A_CRC = 12'h020,
                            A_BC = 12'h024, A_BUSY = 12'h028;

    logic [31:0] crc_q, scratch_q, bytes_q, busy_q;
    logic [1:0]  tail_q;
    logic        led1_q;

    // Reflected CRC update over the low n bytes of d (n 0..4), unrolled to an XOR network.
    function automatic logic [31:0] crc_step(input logic [31:0] c_in, input logic [31:0] d, input logic [2:0] n);
        logic [31:0] c;
        c = c_in;
        for (int b = 0; b < 4; b++) begin
            if (b < int'(n)) begin
                c = c ^ {24'd0, d[8*b +: 8]};
                for (int k = 0; k < 8; k++) c = c[0] ? ((c >> 1) ^ CRC_POLY) : (c >> 1);
            end
        end
        return c;
    endfunction

    logic wr_init, wr_p4, wr_pn;
    assign wr_init = h_we && (h_addr == A_CTRL) && h_wdata[0];
    assign wr_p4   = h_we && (h_addr == A_P4);
    assign wr_pn   = h_we && (h_addr == A_PN);

    logic [31:0] crc_p4, crc_pn;
    assign crc_p4 = crc_step(crc_q, h_wdata, 3'd4);
    assign crc_pn = crc_step(crc_q, h_wdata, {1'b0, tail_q});

    always_ff @(posedge clk) begin
        if (rst) begin
            crc_q <= CRC_INIT; scratch_q <= 32'd0; bytes_q <= 32'd0; busy_q <= 32'd0;
            tail_q <= 2'd0; led1_q <= 1'b0; h_rdata <= 32'd0;
        end else begin
            if (h_we && h_addr == A_SCR)  scratch_q <= h_wdata;
            if (h_we && h_addr == A_TAIL) tail_q <= h_wdata[1:0];
            if (wr_init) begin
                crc_q <= CRC_INIT; bytes_q <= 32'd0; busy_q <= 32'd0;
            end else if (wr_p4) begin
                crc_q <= crc_p4; bytes_q <= bytes_q + 32'd4; busy_q <= busy_q + 32'd1;
            end else if (wr_pn) begin
                crc_q <= crc_pn; bytes_q <= bytes_q + {30'd0, tail_q};
                if (tail_q != 2'd0) busy_q <= busy_q + 32'd1;
            end
            if (wr_p4 || wr_pn) led1_q <= ~led1_q;
            if (h_re) begin
                case (h_addr)
                    A_ID:    h_rdata <= DESIGN_ID;
                    A_BUILD: h_rdata <= build_id;
                    A_SCR:   h_rdata <= scratch_q;
                    A_TAIL:  h_rdata <= {30'd0, tail_q};
                    A_CRC:   h_rdata <= crc_q ^ CRC_FXOR;
                    A_BC:    h_rdata <= bytes_q;
                    A_BUSY:  h_rdata <= busy_q;
                    default: h_rdata <= 32'd0;  // CTRL, PUSH4, PUSH_N, unmapped
                endcase
            end
        end
    end

    assign led = {led1_q, (bytes_q != 32'd0)};
endmodule
