// Simulation-only stand-ins for the Xilinx primitives and XPM macros the design uses.
// Vivado supplies the real ones in synthesis (SYNTHESIS is defined there).
`ifndef SYNTHESIS

module xpm_cdc_array_single #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG = 1,
    parameter int WIDTH = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out
);
    logic [WIDTH-1:0] src_q;
    logic [WIDTH-1:0] sync [DEST_SYNC_FF];
    logic [WIDTH-1:0] d;
    initial begin
        src_q = '0;
        for (int i = 0; i < DEST_SYNC_FF; i++) sync[i] = '0;
    end
    always_ff @(posedge src_clk) src_q <= src_in;
    assign d = (SRC_INPUT_REG != 0) ? src_q : src_in;
    always_ff @(posedge dest_clk) begin
        sync[0] <= d;
        for (int i = 1; i < DEST_SYNC_FF; i++) sync[i] <= sync[i-1];
    end
    assign dest_out = sync[DEST_SYNC_FF-1];
endmodule

// xpm_cdc_single is the one-bit case of the array macro.
module xpm_cdc_single #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_INPUT_REG = 1
) (
    input  logic src_clk,
    input  logic src_in,
    input  logic dest_clk,
    output logic dest_out
);
    xpm_cdc_array_single #(.DEST_SYNC_FF(DEST_SYNC_FF), .INIT_SYNC_FF(INIT_SYNC_FF), .SIM_ASSERT_CHK(SIM_ASSERT_CHK),
                           .SRC_INPUT_REG(SRC_INPUT_REG), .WIDTH(1)) u_arr (
        .src_clk(src_clk), .src_in(src_in), .dest_clk(dest_clk), .dest_out(dest_out));
endmodule

module xpm_cdc_gray #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int REG_OUTPUT = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SIM_LOSSLESS_GRAY_CHK = 0,
    parameter int WIDTH = 2
) (
    input  logic             src_clk,
    input  logic [WIDTH-1:0] src_in_bin,
    input  logic             dest_clk,
    output logic [WIDTH-1:0] dest_out_bin
);
    logic [WIDTH-1:0] gray_src;
    logic [WIDTH-1:0] sync [DEST_SYNC_FF];
    logic [WIDTH-1:0] g;
    logic [WIDTH-1:0] b;
    initial begin
        gray_src = '0;
        for (int i = 0; i < DEST_SYNC_FF; i++) sync[i] = '0;
    end
    always_ff @(posedge src_clk) gray_src <= src_in_bin ^ (src_in_bin >> 1);
    always_ff @(posedge dest_clk) begin
        sync[0] <= gray_src;
        for (int i = 1; i < DEST_SYNC_FF; i++) sync[i] <= sync[i-1];
    end
    assign g = sync[DEST_SYNC_FF-1];
    always_comb begin
        b[WIDTH-1] = g[WIDTH-1];
        for (int i = WIDTH - 2; i >= 0; i--) b[i] = b[i+1] ^ g[i];
    end
    assign dest_out_bin = b;
endmodule

module xpm_cdc_handshake #(
    parameter int DEST_EXT_HSK = 1,
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int SIM_ASSERT_CHK = 0,
    parameter int SRC_SYNC_FF = 4,
    parameter int WIDTH = 1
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
    logic                    src_t, busy, rcv_q, ack_t, seen, req_q;
    logic [WIDTH-1:0]        data_q, out_q;
    logic [SRC_SYNC_FF-1:0]  ack_sync;
    logic [DEST_SYNC_FF-1:0] req_sync;
    initial begin
        src_t = 1'b0; busy = 1'b0; rcv_q = 1'b0; ack_t = 1'b0; seen = 1'b0; req_q = 1'b0;
        data_q = '0; out_q = '0; ack_sync = '0; req_sync = '0;
    end

    always_ff @(posedge src_clk) begin
        ack_sync <= {ack_sync[SRC_SYNC_FF-2:0], ack_t};
        if (src_send && !busy && !rcv_q) begin
            data_q <= src_in;
            src_t  <= ~src_t;
            busy   <= 1'b1;
        end else if (busy && (ack_sync[SRC_SYNC_FF-1] == src_t)) begin
            busy  <= 1'b0;
            rcv_q <= 1'b1;
        end else if (rcv_q && !src_send) begin
            rcv_q <= 1'b0;
        end
    end
    assign src_rcv = rcv_q;

    always_ff @(posedge dest_clk) begin
        req_sync <= {req_sync[DEST_SYNC_FF-2:0], src_t};
        req_q    <= 1'b0;
        if (req_sync[DEST_SYNC_FF-1] != seen) begin
            seen  <= req_sync[DEST_SYNC_FF-1];
            out_q <= data_q;
            req_q <= 1'b1;
            ack_t <= req_sync[DEST_SYNC_FF-1];
        end
    end
    assign dest_out = out_q;
    assign dest_req = req_q;
endmodule

// Reset bridge: asserts at once (combinational from the source), releases DEST_SYNC_FF clocks after the source releases.
module xpm_cdc_async_rst #(
    parameter int DEST_SYNC_FF = 4,
    parameter int INIT_SYNC_FF = 0,
    parameter int RST_ACTIVE_HIGH = 0
) (
    output logic dest_arst,
    input  logic dest_clk,
    input  logic src_arst
);
    logic [DEST_SYNC_FF-1:0] q;
    logic                    arst;
    initial q = '1;
    assign arst = (RST_ACTIVE_HIGH != 0) ? src_arst : ~src_arst;
    always_ff @(posedge dest_clk) begin
        if (arst) q <= '1;
        else      q <= {q[DEST_SYNC_FF-2:0], 1'b0};
    end
    assign dest_arst = (RST_ACTIVE_HIGH != 0) ? (arst | q[DEST_SYNC_FF-1]) : ~(arst | q[DEST_SYNC_FF-1]);
endmodule

// Write side of the memory stand-in: one clock, asynchronous read tap for the other side's registered read.
module xpm_memory_sdpram_wr_stub #(
    parameter int AW = 9,
    parameter int DW = 32
) (
    input  logic          clk,
    input  logic          we,
    input  logic [AW-1:0] waddr,
    input  logic [DW-1:0] din,
    input  logic [AW-1:0] raddr,
    output logic [DW-1:0] rd
);
    logic [DW-1:0] mem [0:(1<<AW)-1];
    always_ff @(posedge clk) begin
        if (we) mem[waddr] <= din;
    end
    assign rd = mem[raddr];
endmodule

module xpm_memory_sdpram #(
    parameter int    ADDR_WIDTH_A = 6,
    parameter int    ADDR_WIDTH_B = 6,
    parameter int    AUTO_SLEEP_TIME = 0,
    parameter int    BYTE_WRITE_WIDTH_A = 32,
    parameter int    CASCADE_HEIGHT = 0,
    parameter string CLOCKING_MODE = "common_clock",
    parameter string ECC_MODE = "no_ecc",
    parameter string MEMORY_INIT_FILE = "none",
    parameter string MEMORY_INIT_PARAM = "0",
    parameter string MEMORY_OPTIMIZATION = "true",
    parameter string MEMORY_PRIMITIVE = "auto",
    parameter int    MEMORY_SIZE = 2048,
    parameter int    MESSAGE_CONTROL = 0,
    parameter int    READ_DATA_WIDTH_B = 32,
    parameter int    READ_LATENCY_B = 2,
    parameter string READ_RESET_VALUE_B = "0",
    parameter string RST_MODE_A = "SYNC",
    parameter string RST_MODE_B = "SYNC",
    parameter int    SIM_ASSERT_CHK = 0,
    parameter int    USE_EMBEDDED_CONSTRAINT = 0,
    parameter int    USE_MEM_INIT = 1,
    parameter string WAKEUP_TIME = "disable_sleep",
    parameter int    WRITE_DATA_WIDTH_A = 32,
    parameter string WRITE_MODE_B = "no_change",
    parameter int    WRITE_PROTECT = 1
) (
    input  logic                                          sleep,
    input  logic                                          clka,
    input  logic                                          ena,
    input  logic [WRITE_DATA_WIDTH_A/BYTE_WRITE_WIDTH_A-1:0] wea,
    input  logic [ADDR_WIDTH_A-1:0]                       addra,
    input  logic [WRITE_DATA_WIDTH_A-1:0]                 dina,
    input  logic                                          injectsbiterra,
    input  logic                                          injectdbiterra,
    input  logic                                          clkb,
    input  logic                                          rstb,
    input  logic                                          enb,
    input  logic                                          regceb,
    input  logic [ADDR_WIDTH_B-1:0]                       addrb,
    output logic [READ_DATA_WIDTH_B-1:0]                  doutb,
    output logic                                          sbiterrb,
    output logic                                          dbiterrb
);
    logic [READ_DATA_WIDTH_B-1:0] rd;
    logic [READ_DATA_WIDTH_B-1:0] dout_q;
    initial dout_q = '0;
    xpm_memory_sdpram_wr_stub #(.AW(ADDR_WIDTH_A), .DW(WRITE_DATA_WIDTH_A)) u_wr (
        .clk(clka), .we(ena && wea[0]), .waddr(addra), .din(dina), .raddr(addrb), .rd(rd));
    always_ff @(posedge clkb) begin
        if (enb) dout_q <= rd;
    end
    assign doutb    = dout_q;
    assign sbiterrb = 1'b0;
    assign dbiterrb = 1'b0;
endmodule

module USR_ACCESSE2 (
    output logic        CFGCLK,
    output logic [31:0] DATA,
    output logic        DATAVALID
);
    assign CFGCLK    = 1'b0;
    assign DATA      = 32'h0;
    assign DATAVALID = 1'b1;
endmodule

module IBUFDS_GTE4 #(
    parameter logic       REFCLK_EN_TX_PATH = 1'b0,
    parameter logic [1:0] REFCLK_HROW_CK_SEL = 2'b00,
    parameter logic [1:0] REFCLK_ICNTL_RX = 2'b00
) (
    input  logic I,
    input  logic IB,
    input  logic CEB,
    output logic O,
    output logic ODIV2
);
    assign O     = I;
    assign ODIV2 = I;
endmodule

module BUFG_GT (
    input  logic       CE,
    input  logic       CEMASK,
    input  logic       CLR,
    input  logic       CLRMASK,
    input  logic [2:0] DIV,
    input  logic       I,
    output logic       O
);
    assign O = I;
endmodule

`endif
