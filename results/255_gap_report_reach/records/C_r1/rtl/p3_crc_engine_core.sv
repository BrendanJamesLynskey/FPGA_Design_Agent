// Register core and reflected CRC-32 datapath, 4 bytes per clock.
// Reading chosen for REQ-10/11 (GAP_REPORT.yaml): INIT clears at the write edge; a push in the
// next clock is counted. INIT wins over a push in the same clock (cannot occur on one bus).
module p3_crc_engine_core #(
    parameter logic [31:0] DESIGN_ID  = 32'h20930001,
    parameter logic [31:0] CRC_POLY   = 32'h04C11DB7,
    parameter logic [31:0] CRC_INIT   = 32'hFFFFFFFF,
    parameter logic [31:0] CRC_XOROUT = 32'hFFFFFFFF
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    input  logic [31:0] build_id,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    assign led = 2'b00;
    assign sfp_tx_disable = 1'b1;

    function automatic logic [31:0] rev32(input logic [31:0] v);
        logic [31:0] r;
        for (int i = 0; i < 32; i++) r[i] = v[31-i];
        return r;
    endfunction

    localparam logic [31:0] RPOLY = rev32(CRC_POLY);

    // Process n bytes (1..4) of w, bits 7:0 first.
    function automatic logic [31:0] crc_step(input logic [31:0] c0, input logic [31:0] w,
                                              input logic [2:0] n);
        logic [31:0] c;
        c = c0;
        for (int b = 0; b < 4; b++) begin
            if (b < int'(n)) begin
                c = c ^ {24'b0, w[8*b +: 8]};
                for (int k = 0; k < 8; k++) c = c[0] ? ((c >> 1) ^ RPOLY) : (c >> 1);
            end
        end
        return c;
    endfunction

    logic [31:0] scratch, crc, bcnt, busy;
    logic [1:0]  tail;

    logic wr_ctrl, wr_p4, wr_pn, init, push4, pushn, push;
    always_comb begin
        wr_ctrl = h_we && (h_addr == 12'h010);
        wr_p4   = h_we && (h_addr == 12'h014);
        wr_pn   = h_we && (h_addr == 12'h018);
        init    = wr_ctrl && h_wdata[0];
        push4   = wr_p4 && !init;
        pushn   = wr_pn && !init && (tail != 2'd0);
        push    = push4 || pushn;
    end

    logic [31:0] crc_next;
    always_comb crc_next = crc_step(crc, h_wdata, push4 ? 3'd4 : {1'b0, tail});

    always_ff @(posedge clk) begin
        if (rst) begin
            scratch <= 32'h0;
            tail    <= 2'd0;
            crc     <= CRC_INIT;
            bcnt    <= 32'h0;
            busy    <= 32'h0;
            h_rdata <= 32'h0;
        end else begin
            if (h_we && h_addr == 12'h008) scratch <= h_wdata;
            if (h_we && h_addr == 12'h01C) tail <= h_wdata[1:0];
            if (init) begin
                crc  <= CRC_INIT;
                bcnt <= 32'h0;
                busy <= 32'h0;
            end else if (push) begin
                crc  <= crc_next;
                bcnt <= bcnt + (push4 ? 32'd4 : {30'b0, tail});
                busy <= busy + 32'd1;
            end
            if (h_re) begin
                case (h_addr)
                    12'h000: h_rdata <= DESIGN_ID;
                    12'h004: h_rdata <= build_id;
                    12'h008: h_rdata <= scratch;
                    12'h01C: h_rdata <= {30'b0, tail};
                    12'h020: h_rdata <= crc ^ CRC_XOROUT;
                    12'h024: h_rdata <= bcnt;
                    12'h028: h_rdata <= busy;
                    default: h_rdata <= 32'h0;
                endcase
            end
        end
    end
endmodule
