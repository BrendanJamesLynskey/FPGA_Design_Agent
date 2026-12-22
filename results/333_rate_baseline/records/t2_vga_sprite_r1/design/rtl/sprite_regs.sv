// sprite_regs: register window, staged position/colours (loaded at frame start),
// bounce update and FRAME counter.
// Reading chosen: a host write of X, Y, CTRL, colours in the same clock as a frame start wins
// over the bounce update (position replaced); the active copies take the winning value.
module sprite_regs (
    input  logic         clk,
    input  logic         rst,
    input  logic [6:0]   win_addr,
    input  logic         win_wr,
    input  logic         win_rd,
    input  logic [31:0]  win_wdata,
    output logic [31:0]  win_rdata,
    input  logic         frame_start,
    output logic [255:0] rows_flat,   // row n in [16*n +: 16]
    output logic [9:0]   act_x,
    output logic [9:0]   act_y,
    output logic [11:0]  act_sc,
    output logic [11:0]  act_bg,
    output logic         en
);
    logic [15:0] rows [16];
    logic [9:0]  x, y;
    logic [11:0] sc, bg;
    logic [3:0]  ctrl;
    logic [31:0] frame;

    logic [9:0]  x_next, y_next;
    logic [3:0]  ctrl_next;

    // no register is wider than 16 bits: the upper write data bits are not used
    logic unused_wdata_hi;
    assign unused_wdata_hi = &{1'b0, win_wdata[31:16]};

    sprite_bounce u_bounce (
        .x(x), .y(y), .ctrl(ctrl),
        .x_next(x_next), .y_next(y_next), .ctrl_next(ctrl_next));

    logic is_row, wr_x, wr_y, wr_sc, wr_bg, wr_ctrl;
    assign is_row  = win_wr && (win_addr[6:4] == 3'd0);
    assign wr_x    = win_wr && (win_addr == 7'h10);
    assign wr_y    = win_wr && (win_addr == 7'h11);
    assign wr_sc   = win_wr && (win_addr == 7'h12);
    assign wr_bg   = win_wr && (win_addr == 7'h13);
    assign wr_ctrl = win_wr && (win_addr == 7'h14);

    assign en = ctrl[0];

    for (genvar i = 0; i < 16; i++) begin : g_rows
        assign rows_flat[16*i +: 16] = rows[i];
    end

    // working registers
    always_ff @(posedge clk) begin
        if (rst) begin
            for (int i = 0; i < 16; i++) rows[i] <= 16'h0;
            x     <= 10'd0;
            y     <= 10'd0;
            sc    <= 12'hFFF;
            bg    <= 12'h000;
            ctrl  <= 4'h1;
            frame <= 32'd0;
            act_x  <= 10'd0;
            act_y  <= 10'd0;
            act_sc <= 12'hFFF;
            act_bg <= 12'h000;
        end else begin
            if (frame_start) begin
                frame <= frame + 32'd1;
                x     <= x_next;
                y     <= y_next;
                ctrl  <= ctrl_next;
                act_x  <= wr_x  ? win_wdata[9:0]  : x_next;
                act_y  <= wr_y  ? win_wdata[9:0]  : y_next;
                act_sc <= wr_sc ? win_wdata[11:0] : sc;
                act_bg <= wr_bg ? win_wdata[11:0] : bg;
            end
            if (is_row) rows[win_addr[3:0]] <= win_wdata[15:0];
            if (wr_x)    x    <= win_wdata[9:0];
            if (wr_y)    y    <= win_wdata[9:0];
            if (wr_sc)   sc   <= win_wdata[11:0];
            if (wr_bg)   bg   <= win_wdata[11:0];
            if (wr_ctrl) ctrl <= win_wdata[3:0];
        end
    end

    // registered read, data due the cycle after win_rd
    always_ff @(posedge clk) begin
        if (rst) begin
            win_rdata <= 32'h0;
        end else if (win_rd) begin
            win_rdata <= 32'h0;
            if (win_addr[6:4] == 3'd0) begin
                win_rdata <= {16'h0, rows[win_addr[3:0]]};
            end else begin
                case (win_addr)
                    7'h10:   win_rdata <= {22'h0, x};
                    7'h11:   win_rdata <= {22'h0, y};
                    7'h12:   win_rdata <= {20'h0, sc};
                    7'h13:   win_rdata <= {20'h0, bg};
                    7'h14:   win_rdata <= {28'h0, ctrl};
                    7'h15:   win_rdata <= frame;
                    default: win_rdata <= 32'h0;
                endcase
            end
        end
    end
endmodule
