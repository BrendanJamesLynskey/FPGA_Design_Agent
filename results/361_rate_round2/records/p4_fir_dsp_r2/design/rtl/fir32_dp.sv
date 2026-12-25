// clk_dp side: run controller, FIR, output-FIFO writer and completion sender.
//   rst       : synchronous reset = power-on/reset OR CLEAR (stops the run, clears history and counters)
//   rst_hard  : synchronous reset without CLEAR (the completion sender is only reset by the system reset)
// A run starts on cmd_req with a budget (room in the output FIFO at RUN time), reads the input FIFO
// one sample per clock until it is empty or the budget is used, waits for the pipeline to drain and then
// sends {sat count, sample count} to the clk_25 side through a handshake.
module fir32_dp #(
    parameter int DATA_WIDTH  = 16,
    parameter int N_TAPS      = 32,
    parameter int COEF_WIDTH  = 16,
    parameter int OUT_SHIFT   = 15,
    parameter int ROUND_CONST = 16384,
    parameter int CNTW        = 11
) (
    input  logic                  clk,
    input  logic                  rst,
    input  logic                  rst_hard,
    // run command (from the clk_25 side, handshake)
    input  logic                  cmd_req,
    input  logic [CNTW-1:0]       cmd_budget,
    // input FIFO (read side)
    input  logic                  in_empty,
    input  logic                  in_rd_busy,
    input  logic [DATA_WIDTH-1:0] in_dout,
    output logic                  in_rd_en,
    // output FIFO (write side)
    input  logic                  out_full,
    input  logic                  out_busy,
    output logic                  out_wr_en,
    output logic [DATA_WIDTH-1:0] out_din,
    // completion (to the clk_25 side, handshake)
    input  logic                  comp_rcv,
    output logic                  comp_send,
    output logic [2*CNTW-1:0]     comp_data
);
    typedef enum logic [1:0] {R_IDLE, R_RUN, R_DRAIN} rstate_t;
    rstate_t st;
    logic [CNTW-1:0] budget, issued, nout, nsat;
    logic            x_valid;
    logic [DATA_WIDTH-1:0] x_data;
    logic            y_valid, y_sat;
    logic [DATA_WIDTH-1:0] y_data;
    logic            comp_pulse;
    logic [CNTW-1:0] comp_n, comp_s;

    wire rd_en = (st == R_RUN) && !in_empty && !in_rd_busy && !out_full && !out_busy && (issued != budget);
    assign in_rd_en = rd_en;

    always_ff @(posedge clk) begin
        x_data <= in_dout;
        if (rst) begin
            st <= R_IDLE; budget <= '0; issued <= '0; nout <= '0; nsat <= '0;
            x_valid <= 1'b0; comp_pulse <= 1'b0; comp_n <= '0; comp_s <= '0;
        end else begin
            x_valid    <= rd_en;
            comp_pulse <= 1'b0;
            if (y_valid) begin
                nout <= nout + 1'b1;
                if (y_sat) nsat <= nsat + 1'b1;
            end
            case (st)
                R_IDLE: if (cmd_req) begin
                    budget <= cmd_budget; issued <= '0; nout <= '0; nsat <= '0; st <= R_RUN;
                end
                R_RUN: begin
                    if (rd_en) issued <= issued + 1'b1;
                    else       st <= R_DRAIN;
                end
                default: if (nout == issued) begin   // R_DRAIN: every issued sample has left the pipeline
                    comp_pulse <= 1'b1; comp_n <= nout; comp_s <= nsat; st <= R_IDLE;
                end
            endcase
        end
    end

    fir_sym #(.N_TAPS(N_TAPS), .DATA_WIDTH(DATA_WIDTH), .COEF_WIDTH(COEF_WIDTH),
              .OUT_SHIFT(OUT_SHIFT), .ROUND_CONST(ROUND_CONST)) u_fir (
        .clk(clk), .rst(rst), .in_valid(x_valid), .in_data(x_data),
        .out_valid(y_valid), .out_data(y_data), .out_sat(y_sat));

    assign out_wr_en = y_valid;
    assign out_din   = y_data;

    // ---- completion sender: reset only by the system reset ----
    typedef enum logic [1:0] {T_IDLE, T_SEND, T_WAIT} tstate_t;
    tstate_t ts;
    always_ff @(posedge clk) begin
        if (rst_hard) begin
            ts <= T_IDLE; comp_send <= 1'b0; comp_data <= '0;
        end else begin
            case (ts)
                T_IDLE: if (comp_pulse) begin
                    comp_data <= {comp_s, comp_n}; comp_send <= 1'b1; ts <= T_SEND;
                end
                T_SEND: if (comp_rcv) begin comp_send <= 1'b0; ts <= T_WAIT; end
                default: if (!comp_rcv) ts <= T_IDLE;
            endcase
        end
    end
endmodule
