# Requirements needed before this design can go on

A not covered was found at stage 2 (rtl-design-creation) and confirmed (REQ-16 only says h_rdata shows the addressed register within 2 clocks after h_re, and REQ-32 only says it holds until the next h_re. Neither says whether the value is sampled at h_re or when h_rdata is shown, so a push in the clock after h_re can be in or out of the read. REQ-17 (write takes effect 1 clock after h_we) doesn't fix this either. The cited REQ-27 and REQ-28 concern BUSY_CYCLES for PUSH_N and have nothing to do with read timing.). The run is paused, not failed. Answer in `requirements_answers.yaml` (`G1: <your answer>`), then `python -m agent resume <run-id>`.

- Question G1: A PUSH4 or PUSH_N is written in the clock after the h_re of a CRC read, that is inside the window in which h_rdata may still be settling (at most 2 clocks after h_re). No requirement says whether that push is part of the value the read returns, or whether the read value is fixed at the h_re clock.
- Why the design cannot proceed: The model and the directed read-then-push test must assert one exact CRC value for this case, and two readings are both consistent with the requirements as written (CRC sampled at h_re, or CRC sampled when h_rdata is shown), so the RTL, the model and the test cannot all be made to agree without choosing.
- Proposed reading (the default): The read returns the CRC as it was at the h_re clock, plus nothing pushed after it; a push in the next clock shows in the next read.
- Requirements concerned: REQ-27, REQ-28
- Evidence: planted by hand for brief 253; requirements REQ-27 and REQ-28 (h_rdata within 2 clocks of h_re and held) say nothing about pushes inside that window.
