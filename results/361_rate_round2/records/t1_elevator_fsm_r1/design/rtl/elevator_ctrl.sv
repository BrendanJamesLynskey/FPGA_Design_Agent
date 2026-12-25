// elevator_ctrl: four-floor lift FSM (IDLE, MOVING, DOOR), PENDING latch, shared timer, MOVES counter.
// One clock, synchronous active-high reset. Behaviour is cycle-exact with model.py.
module elevator_ctrl #(
    parameter int FLOOR_CYCLES = 150000000,
    parameter int DOOR_CYCLES  = 200000000
) (
    input  logic        clk,
    input  logic        rst,        // synchronous, active high
    input  logic [3:0]  sw_s,       // synchronised call switches, bit k = floor k
    input  logic        wr_en,      // shell write to PENDING (one clock)
    input  logic [3:0]  wr_bits,    // bit k = 1: call floor k
    output logic [1:0]  floor,
    output logic        dir,        // 0 up, 1 down
    output logic [3:0]  pending,
    output logic [1:0]  state,      // 0 IDLE, 1 MOVING, 2 DOOR
    output logic [15:0] moves
);
    localparam logic [1:0] S_IDLE = 2'd0, S_MOVING = 2'd1, S_DOOR = 2'd2;
    localparam logic [31:0] FLOOR_N = 32'(FLOOR_CYCLES);
    localparam logic [31:0] DOOR_N  = 32'(DOOR_CYCLES);

    logic [3:0]  sw_prev;
    logic [31:0] cnt;

    logic [3:0]  edges, wmask, pe, n_pend;
    logic [1:0]  n_floor, nf;
    logic        n_dir;
    logic [1:0]  n_state;
    logic [31:0] n_cnt, cnt_inc;
    logic [15:0] n_moves;

    // floors above / below f, as masks
    function automatic logic [3:0] above(input logic [1:0] f);
        above = 4'b1110 << f;
    endfunction
    function automatic logic [3:0] below(input logic [1:0] f);
        below = ~(4'b1111 << f);
    endfunction
    // any call ahead of floor f when travelling in direction d
    function automatic logic ahead(input logic d, input logic [1:0] f, input logic [3:0] p);
        ahead = d ? (|(p & below(f))) : (|(p & above(f)));
    endfunction

    assign edges   = sw_s & ~sw_prev;
    // A shell write for the floor whose door is open now is ignored (decided on the state before the clock).
    assign wmask   = (wr_en ? wr_bits : 4'b0000) & ~((state == S_DOOR) ? (4'b0001 << floor) : 4'b0000);
    assign pe      = pending | wmask;
    assign cnt_inc = cnt + 32'd1;
    assign nf      = dir ? (floor - 2'd1) : (floor + 2'd1);

    always_comb begin
        n_floor = floor;
        n_dir   = dir;
        n_state = state;
        n_cnt   = cnt;
        n_moves = moves;
        n_pend  = pe;
        case (state)
            S_IDLE: begin
                if (pe != 4'b0000) begin
                    if (pe[floor]) begin
                        n_pend  = pe & ~(4'b0001 << floor);
                        n_state = S_DOOR;
                        n_cnt   = 32'd0;
                    end else begin
                        if (!ahead(dir, floor, pe)) n_dir = ~dir;
                        n_state = S_MOVING;
                        n_cnt   = 32'd0;
                    end
                end
            end
            S_MOVING: begin
                n_cnt = cnt_inc;
                if (cnt_inc >= FLOOR_N) begin
                    n_floor = nf;
                    n_moves = moves + 16'd1;
                    n_cnt   = 32'd0;
                    if (pe[nf]) begin
                        n_pend  = pe & ~(4'b0001 << nf);
                        n_state = S_DOOR;
                    end else if (pe != 4'b0000) begin
                        if (!ahead(dir, nf, pe)) n_dir = ~dir;
                    end else begin
                        n_state = S_IDLE;
                    end
                end
            end
            S_DOOR: begin
                n_cnt = cnt_inc;
                if (cnt_inc >= DOOR_N) begin
                    n_state = S_IDLE;
                    n_cnt   = 32'd0;
                end
            end
            default: n_state = S_IDLE;
        endcase
        // Switch-edge calls land after the state update; a call for the floor whose door is
        // now open is ignored.
        for (int k = 0; k < 4; k++) begin
            if (edges[k] && !(n_state == S_DOOR && n_floor == 2'(k))) n_pend[k] = 1'b1;
        end
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            floor   <= 2'd0;
            dir     <= 1'b0;
            pending <= 4'b0000;
            state   <= S_IDLE;
            moves   <= 16'd0;
            cnt     <= 32'd0;
            sw_prev <= 4'b0000;
        end else begin
            floor   <= n_floor;
            dir     <= n_dir;
            pending <= n_pend;
            state   <= n_state;
            moves   <= n_moves;
            cnt     <= n_cnt;
            sw_prev <= sw_s;
        end
    end
endmodule
