# Bring-up of the serial console (rehearsal text, brief 376)

Written by the rehearsal's scripted role. It was never run on a board.

## Setup
Connect the board's USB cable; open the serial port at 115200 baud, 8N1.

## Testing
1. Press reset. Pass: one line `MBVCON 1.0 SELFTEST PASS`.

## Debug aids
The debug build probes the two serial pins.

## If it fails
Record the line received and stop.
