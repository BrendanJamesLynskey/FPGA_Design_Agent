A byte stream with a valid/ready handshake at both ends. Add one to each byte and send it out as a 16-bit word (the upper byte is zero).
The input and the output are each registered so that no ready or valid path runs through the block.
