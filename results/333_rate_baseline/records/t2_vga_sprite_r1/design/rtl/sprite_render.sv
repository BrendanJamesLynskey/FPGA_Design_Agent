// sprite_render: hit test, clipping, colour select, registered RGB444 and HS/VS.
// h and v are stable for the 4 clocks between pixel enables, so the hit test is a two-stage
// pipeline running every clock (settled before the next enable); the output registers load
// on pix_en from the counters, as in the reference model.
module sprite_render (
    input  logic         clk,
    input  logic         rst,
    input  logic         pix_en,
    input  logic [9:0]   h,
    input  logic [9:0]   v,
    input  logic [255:0] rows_flat,
    input  logic [9:0]   act_x,
    input  logic [9:0]   act_y,
    input  logic [11:0]  act_sc,
    input  logic [11:0]  act_bg,
    input  logic         en,
    output logic [3:0]   r,
    output logic [3:0]   g,
    output logic [3:0]   b,
    output logic         hs,
    output logic         vs
);
    // stage 1
    logic [11:0] dx1, dy1;
    logic        vis1;
    // stage 2
    logic [15:0] row2;
    logic [3:0]  idx2;
    logic        hit2, vis2;

    logic [15:0] rows_a [16];
    for (genvar i = 0; i < 16; i++) begin : g_rows
        assign rows_a[i] = rows_flat[16*i +: 16];
    end

    always_ff @(posedge clk) begin
        dx1  <= {2'b00, h} - {2'b00, act_x};
        dy1  <= {2'b00, v} - {2'b00, act_y};
        vis1 <= (h < 10'd640) && (v < 10'd480);
        row2 <= rows_a[dy1[3:0]];
        idx2 <= ~dx1[3:0];                        // bit 15 is the leftmost pixel
        hit2 <= (dx1[11:4] == 8'h00) && (dy1[11:4] == 8'h00);
        vis2 <= vis1;
    end

    logic [11:0] colour;
    always_comb begin
        colour = 12'h000;
        if (vis2) begin
            colour = act_bg;
            if (en && hit2 && row2[idx2]) colour = act_sc;
        end
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            r  <= 4'h0;
            g  <= 4'h0;
            b  <= 4'h0;
            hs <= 1'b1;
            vs <= 1'b1;
        end else if (pix_en) begin
            r  <= colour[11:8];
            g  <= colour[7:4];
            b  <= colour[3:0];
            hs <= ~((h >= 10'd656) && (h < 10'd752));
            vs <= ~((v >= 10'd490) && (v < 10'd492));
        end
    end
endmodule
