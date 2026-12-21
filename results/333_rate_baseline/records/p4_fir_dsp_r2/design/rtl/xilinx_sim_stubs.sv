// Simulation-only stand-ins for the Xilinx primitives and XPM macros this design uses.
// Vivado supplies the real ones in synthesis; none of this is compiled with SYNTHESIS defined.
`ifndef SYNTHESIS

module BUFG (
    input  logic I,
    output logic O
);
    assign O = I;
endmodule

module MMCME4_BASE #(
    parameter real   CLKIN1_PERIOD    = 10.0,
    parameter real   CLKFBOUT_MULT_F  = 5.0,
    parameter real   CLKOUT0_DIVIDE_F = 1.0,
    parameter int    DIVCLK_DIVIDE    = 1,
    parameter string STARTUP_WAIT     = "FALSE"
) (
    input  logic CLKIN1,
    input  logic CLKFBIN,
    input  logic RST,
    input  logic PWRDWN,
    output logic CLKOUT0,
    output logic CLKFBOUT,
    output logic LOCKED
);
    // Model only: the output follows the input (the top is not simulated at speed).
    assign CLKOUT0  = CLKIN1;
    assign CLKFBOUT = CLKIN1;
    assign LOCKED   = 1'b1;
endmodule

module xpm_cdc_single #(
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 1
) (
    input  logic src_clk,
    input  logic src_in,
    input  logic dest_clk,
    output logic dest_out
);
    logic [DEST_SYNC_FF-1:0] sync_q;
    initial sync_q = '0;
    always_ff @(posedge dest_clk) sync_q <= {sync_q[DEST_SYNC_FF-2:0], src_in};
    assign dest_out = sync_q[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG  = 1,
    parameter int WIDTH          = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out
);
    logic [WIDTH-1:0] sync_q [DEST_SYNC_FF];
    initial begin
        for (int i = 0; i < DEST_SYNC_FF; i++) sync_q[i] = '0;
    end
    always_ff @(posedge dest_clk) begin
        sync_q[0] <= src_in;
        for (int i = 1; i < DEST_SYNC_FF; i++) sync_q[i] <= sync_q[i-1];
    end
    assign dest_out = sync_q[DEST_SYNC_FF-1];
endmodule

module xpm_cdc_gray #(
    parameter int DEST_SYNC_FF          = 4,
    parameter int INIT_SYNC_FF          = 0,
    parameter int REG_OUTPUT            = 0,
    parameter int SIM_ASSERT_CHK        = 0,
    parameter int SIM_LOSSLESS_GRAY_CHK = 0,
    parameter int WIDTH                 = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in_bin,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out_bin
);
    logic [WIDTH-1:0] src_gray;
    logic [WIDTH-1:0] sync_q [DEST_SYNC_FF];
    initial begin
        src_gray = '0;
        for (int i = 0; i < DEST_SYNC_FF; i++) sync_q[i] = '0;
    end
    function automatic logic [WIDTH-1:0] g2b(input logic [WIDTH-1:0] g);
        logic [WIDTH-1:0] b;
        b[WIDTH-1] = g[WIDTH-1];
        for (int i = WIDTH - 2; i >= 0; i--) b[i] = b[i+1] ^ g[i];
        return b;
    endfunction
    always_ff @(posedge src_clk) src_gray <= src_in_bin ^ (src_in_bin >> 1);
    always_ff @(posedge dest_clk) begin
        sync_q[0] <= src_gray;
        for (int i = 1; i < DEST_SYNC_FF; i++) sync_q[i] <= sync_q[i-1];
    end
    assign dest_out_bin = g2b(sync_q[DEST_SYNC_FF-1]);
endmodule

module xpm_cdc_handshake #(
    parameter int DEST_EXT_HSK   = 1,
    parameter int DEST_SYNC_FF   = 4,
    parameter int INIT_SYNC_FF   = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_SYNC_FF    = 4,
    parameter int WIDTH          = 1
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             src_send,
    output logic             src_rcv,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out,
    output logic             dest_req,
    input  logic             dest_ack
);
    // Level handshake: src_send is held until src_rcv; dest_req is a one-clock pulse.
    logic [DEST_SYNC_FF-1:0] req_sync;
    logic [SRC_SYNC_FF-1:0]  ack_sync;
    logic                    req_q, ack_lvl;
    initial begin
        req_sync = '0; ack_sync = '0; req_q = 1'b0; ack_lvl = 1'b0;
        dest_out = '0; dest_req = 1'b0;
    end
    wire req_d = req_sync[DEST_SYNC_FF-1];
    always_ff @(posedge dest_clk) begin
        req_sync <= {req_sync[DEST_SYNC_FF-2:0], src_send};
        req_q    <= req_d;
        dest_req <= req_d & ~req_q;
        if (req_d & ~req_q) dest_out <= src_in;
        ack_lvl  <= req_d;
    end
    always_ff @(posedge src_clk) ack_sync <= {ack_sync[SRC_SYNC_FF-2:0], ack_lvl};
    assign src_rcv = ack_sync[SRC_SYNC_FF-1];
endmodule

module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF    = 4,
    parameter int INIT_SYNC_FF    = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    input  logic src_arst,
    input  logic dest_clk,
    output logic dest_arst
);
    // Model: asserts at once, releases DEST_SYNC_FF clocks after the source releases.
    logic [DEST_SYNC_FF-1:0] chain;
    initial chain = '1;
    always_ff @(posedge dest_clk) begin
        if (src_arst) chain <= '1;
        else          chain <= {chain[DEST_SYNC_FF-2:0], 1'b0};
    end
    assign dest_arst = src_arst | chain[DEST_SYNC_FF-1];
endmodule

module xpm_fifo_async #(
    parameter int    CDC_SYNC_STAGES  = 2,
    parameter string FIFO_MEMORY_TYPE = "auto",
    parameter int    FIFO_READ_LATENCY = 1,
    parameter int    FIFO_WRITE_DEPTH = 2048,
    parameter int    READ_DATA_WIDTH  = 32,
    parameter string READ_MODE        = "std",
    parameter string USE_ADV_FEATURES = "0707",
    parameter int    WRITE_DATA_WIDTH = 32
) (
    input  logic                       sleep,
    input  logic                       rst,
    input  logic                       wr_clk,
    input  logic                       wr_en,
    input  logic [WRITE_DATA_WIDTH-1:0] din,
    output logic                       full,
    output logic                       wr_rst_busy,
    input  logic                       rd_clk,
    input  logic                       rd_en,
    output logic [READ_DATA_WIDTH-1:0] dout,
    output logic                       empty,
    output logic                       rd_rst_busy
);
    // First-word-fall-through model with gray-pointer exchange (3 clocks each way).
    // rst is in the wr_clk domain; the busy flags stay up for a few clocks after it falls.
    localparam int AW = $clog2(FIFO_WRITE_DEPTH);
    logic [WRITE_DATA_WIDTH-1:0] mem [FIFO_WRITE_DEPTH];
    logic [AW:0] wptr, rptr;
    logic [AW:0] wgs1, wgs2, wgs3, rgs1, rgs2, rgs3;
    logic [1:0]  hold;
    logic        rb1, rb2, wbusy;
    initial begin
        wptr = '0; rptr = '0;
        wgs1 = '0; wgs2 = '0; wgs3 = '0; rgs1 = '0; rgs2 = '0; rgs3 = '0;
        hold = 2'd0; rb1 = 1'b0; rb2 = 1'b0;
    end
    function automatic logic [AW:0] g2b(input logic [AW:0] g);
        logic [AW:0] b;
        b[AW] = g[AW];
        for (int i = AW - 1; i >= 0; i--) b[i] = b[i+1] ^ g[i];
        return b;
    endfunction
    wire [AW:0] rptr_w = g2b(rgs3);
    assign wbusy       = rst | (hold != 2'd0);
    assign wr_rst_busy = wbusy;
    assign full        = (wptr[AW] != rptr_w[AW]) && (wptr[AW-1:0] == rptr_w[AW-1:0]);
    always_ff @(posedge wr_clk) begin
        if (rst)                hold <= 2'd2;
        else if (hold != 2'd0)  hold <= hold - 2'd1;
        rgs1 <= rptr ^ (rptr >> 1);
        rgs2 <= rgs1;
        rgs3 <= rgs2;
        if (wbusy) wptr <= '0;
        else if (wr_en && !full) begin
            mem[wptr[AW-1:0]] <= din;
            wptr <= wptr + (AW+1)'(1);
        end
    end
    assign empty       = rb1 | rb2 | (g2b(wgs3) == rptr);
    assign rd_rst_busy = rb1 | rb2;
    assign dout        = mem[rptr[AW-1:0]];
    always_ff @(posedge rd_clk) begin
        rb1  <= wbusy;
        rb2  <= rb1;
        wgs1 <= wptr ^ (wptr >> 1);
        wgs2 <= wgs1;
        wgs3 <= wgs2;
        if (rb2)                     rptr <= '0;
        else if (rd_en && !empty)    rptr <= rptr + (AW+1)'(1);
    end
endmodule

`endif
