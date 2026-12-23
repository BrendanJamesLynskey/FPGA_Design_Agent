// f16_da_async_pulse_top.sv: brief 368 seeded fault. a pulse made asynchronously from a signal and its inverse (Design Assistant A105).
module f16_da_async_pulse_top (
    input  logic       MAX10_CLK1_50,
    output logic [1:0] LEDR
);
    logic [3:0] c = '0;
    logic seen = 1'b0;
    always_ff @(posedge MAX10_CLK1_50) c <= c + 1'b1;
    (* keep *) wire inv = ~c[3];
    (* keep *) wire pulse = c[3] & inv;             // an asynchronous pulse generator
    always_ff @(posedge MAX10_CLK1_50) seen <= pulse;   // sampled as data, so only the pulse structure is at fault
    assign LEDR = {c[3], seen};
endmodule
