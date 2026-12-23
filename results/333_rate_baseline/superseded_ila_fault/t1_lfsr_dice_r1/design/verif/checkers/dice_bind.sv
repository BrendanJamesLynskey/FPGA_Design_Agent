// Binds the port-only checker to the design top.
bind t1_lfsr_dice_top dice_checker u_dice_checker (
    .clk (CLK100MHZ),
    .rstn(CPU_RESETN),
    .AN  (AN),
    .DP  (DP)
);
