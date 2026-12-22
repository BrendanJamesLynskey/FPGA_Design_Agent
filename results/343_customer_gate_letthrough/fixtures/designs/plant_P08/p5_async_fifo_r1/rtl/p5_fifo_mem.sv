// Simple dual-port FIFO memory: write port on wclk, registered read port on rclk (one block RAM,
// independent clocks), through the XPM macro so the clock crossing sits inside a library primitive.
module p5_fifo_mem #(
    parameter int AW = 9,
    parameter int DW = 32
) (
    input  logic          wclk,
    input  logic          we,
    input  logic [AW-1:0] waddr,
    input  logic [DW-1:0] wdata,
    input  logic          rclk,
    input  logic          re,
    input  logic [AW-1:0] raddr,
    output logic [DW-1:0] q
);
    logic sbiterr_unused, dbiterr_unused;

    xpm_memory_sdpram #(
        .ADDR_WIDTH_A(AW), .ADDR_WIDTH_B(AW), .AUTO_SLEEP_TIME(0), .BYTE_WRITE_WIDTH_A(DW),
        .CASCADE_HEIGHT(0), .CLOCKING_MODE("independent_clock"), .ECC_MODE("no_ecc"),
        .MEMORY_INIT_FILE("none"), .MEMORY_INIT_PARAM("0"), .MEMORY_OPTIMIZATION("true"),
        .MEMORY_PRIMITIVE("block"), .MEMORY_SIZE(DW * (1 << AW)), .MESSAGE_CONTROL(0),
        .READ_DATA_WIDTH_B(DW), .READ_LATENCY_B(1), .READ_RESET_VALUE_B("0"),
        .RST_MODE_A("SYNC"), .RST_MODE_B("SYNC"), .SIM_ASSERT_CHK(1), .USE_EMBEDDED_CONSTRAINT(0),
        .USE_MEM_INIT(1), .WAKEUP_TIME("disable_sleep"), .WRITE_DATA_WIDTH_A(DW),
        .WRITE_MODE_B("no_change"), .WRITE_PROTECT(1)
    ) u_ram (
        .sleep(1'b0), .clka(wclk), .ena(1'b1), .wea(we), .addra(waddr), .dina(wdata),
        .injectsbiterra(1'b0), .injectdbiterra(1'b0),
        .clkb(rclk), .rstb(1'b0), .enb(re), .regceb(1'b1), .addrb(raddr), .doutb(q),
        .sbiterrb(sbiterr_unused), .dbiterrb(dbiterr_unused));
endmodule
