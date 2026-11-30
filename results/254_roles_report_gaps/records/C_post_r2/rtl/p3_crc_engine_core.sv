// CRC-32 engine register core: 4 bytes per clock, no vendor primitive.
module p3_crc_engine_core #(
    parameter logic [31:0] DESIGN_ID = 32'h20930001,
    parameter logic [31:0] CRC_POLY_REFLECTED = 32'hEDB88320
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    input  logic [31:0] usr_access,
    output logic [1:0]  led_o
);
    logic [31:0] crc_state = 32'hFFFFFFFF;
    logic [31:0] byte_count = 32'd0;
    logic [31:0] busy_cycles = 32'd0;
    logic [31:0] scratch = 32'd0;
    logic [1:0]  tail_len = 2'd0;
    logic        pushed = 1'b0;
    logic [24:0] div = 25'd0;
    logic [31:0] rd_val = 32'd0;

    // Write decode (a write takes effect the clock after h_we).
    logic wr_init, do_push4, do_pushn;
    assign wr_init  = h_we && (h_addr == 12'h010) && h_wdata[0];
    // INIT wins over a push in the same clock (push dropped).
    assign do_push4 = h_we && (h_addr == 12'h014) && !wr_init;
    assign do_pushn = h_we && (h_addr == 12'h018) && (tail_len != 2'd0);

    // Combinational fold of up to 4 bytes.
    logic [2:0]  nbytes;
    logic [31:0] fold;
    always_comb begin
        nbytes = do_push4 ? 3'd4 : {1'b0, tail_len};
        fold = crc_state;
        for (int i = 0; i < 4; i++) begin
            if (i < int'(nbytes)) begin
                fold = fold ^ {24'd0, h_wdata[8*i +: 8]};
                for (int b = 0; b < 8; b++) begin
                    fold = fold[0] ? ((fold >> 1) ^ CRC_POLY_REFLECTED) : (fold >> 1);
                end
            end
        end
    end

    always_ff @(posedge clk) begin
        div <= div + 25'd1;
        if (rst) begin
            crc_state   <= 32'hFFFFFFFF;
            byte_count  <= 32'd0;
            busy_cycles <= 32'd0;
            scratch     <= 32'd0;
            tail_len    <= 2'd0;
            pushed      <= 1'b0;
            div         <= 25'd0;
        end else begin
            if (h_we && (h_addr == 12'h008)) scratch <= h_wdata;
            if (h_we && (h_addr == 12'h01C)) tail_len <= h_wdata[1:0];
            if (wr_init) begin
                crc_state   <= 32'hFFFFFFFF;
                byte_count  <= 32'd0;
                busy_cycles <= 32'd0;
            end else if (do_push4 || do_pushn) begin
                crc_state   <= fold;
                byte_count  <= byte_count + {29'd0, nbytes};
                busy_cycles <= busy_cycles + 32'd1;
                pushed      <= 1'b1;
            end
        end
    end

    // Registered read mux: sees pre-edge state, valid 1 clock after h_re, held.
    always_ff @(posedge clk) begin
        if (rst) rd_val <= 32'd0;
        else if (h_re) begin
            case (h_addr)
                12'h000: rd_val <= DESIGN_ID;
                12'h004: rd_val <= usr_access;
                12'h008: rd_val <= scratch;
                12'h01C: rd_val <= {30'd0, tail_len};
                12'h020: rd_val <= crc_state ^ 32'hFFFFFFFF;
                12'h024: rd_val <= byte_count;
                12'h028: rd_val <= busy_cycles;
                default: rd_val <= 32'd0;
            endcase
        end
    end
    assign h_rdata = rd_val;
    assign led_o = {pushed, div[24]};
endmodule
