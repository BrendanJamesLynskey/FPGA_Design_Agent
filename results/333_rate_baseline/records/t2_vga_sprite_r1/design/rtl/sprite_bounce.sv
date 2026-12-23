// sprite_bounce: next position and direction at a frame start (combinational).
// X >= 624 (Y >= 464) always moves toward the screen; 0 reverses to positive.
module sprite_bounce (
    input  logic [9:0] x,
    input  logic [9:0] y,
    input  logic [3:0] ctrl,
    output logic [9:0] x_next,
    output logic [9:0] y_next,
    output logic [3:0] ctrl_next
);
    logic dxn, dyn;

    always_comb begin
        x_next    = x;
        y_next    = y;
        ctrl_next = ctrl;
        dxn       = ctrl[2];
        dyn       = ctrl[3];
        if (ctrl[1]) begin
            if (x >= 10'd624)     dxn = 1'b1;
            else if (x == 10'd0)  dxn = 1'b0;
            if (y >= 10'd464)     dyn = 1'b1;
            else if (y == 10'd0)  dyn = 1'b0;
            x_next    = dxn ? x - 10'd1 : x + 10'd1;
            y_next    = dyn ? y - 10'd1 : y + 10'd1;
            ctrl_next = {dyn, dxn, ctrl[1:0]};
        end
    end
endmodule
