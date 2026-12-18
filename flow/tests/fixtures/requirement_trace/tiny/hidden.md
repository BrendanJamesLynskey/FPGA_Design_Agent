# Hidden spec (oracle only)
- A write of GATE_LEN below 1,000 is stored as 1,000 (clamped).
- A write of GATE_LEN while BUSY is ignored.
- sfp_tx_disable is driven 1 from reset on, always.
- Unmapped addresses read 0.
