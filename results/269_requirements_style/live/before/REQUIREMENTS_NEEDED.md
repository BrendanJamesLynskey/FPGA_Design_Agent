# Requirements needed before this design can proceed

Requirements readiness stopped: no answer was available for the open questions. Nothing was built.

Answer each question in `requirements_answers.yaml` (`Q1: <your answer>`, or `Q1: {answer: ..., who: ...}`), then run again; or answer through the interview.

| Id | Topic | Question | Where it came from |
|---|---|---|---|
| Q1 | requirement | Please restate REQ-01 so that one statement can be checked: say what a check can measure, for example a value, a count of clocks or an exact behaviour | code (RDY-CLEAR-01) |
| Q2 | requirement | Please restate REQ-02 so that one statement can be checked: say what a check can measure, for example a value, a count of clocks or an exact behaviour | code (RDY-CLEAR-01) |
| Q3 | requirement | Please restate REQ-05 so that one statement can be checked: say what a check can measure, for example a value, a count of clocks or an exact behaviour | code (RDY-CLEAR-01) |
| Q4 | throughput and latency | What toggle period or blink frequency should the LED have (e.g. 2 Hz, 10 Hz), given 'quickly' and 'easy to see' are not numbers? | reviewer (RDY-REV-01) |
| Q5 | numeric formats | What does the count represent (button presses, blink toggles, or something else), and at the 8-bit maximum should it hold (saturate) or wrap to 0? | reviewer (RDY-REV-01) |
| Q6 | I/O standards and board pins | Which of the 8 LEDs blink, and which show the count? Does the count use all 8 bits (in which case blinking and count conflict), or is one LED the blinker and the other seven the count? | reviewer (RDY-REV-01) |
| Q7 | error and back-pressure | What should a button press do (increment the count, reset it, pause blinking), on which edge or level is a press active, and what debounce interval in ms should be used? | reviewer (RDY-REV-01) |
| Q8 | requirement | What does the count become after this press? (Scenario: The count is at its maximum value (all 8 led bits showing 255, or the maximum the design supports) and a valid button press is accepted.) Two careful readers of the requirements disagree about this; what is the intended behaviour? | readers (RDY-READ-01) |
| Q9 | requirement | What is the value of led[7:0] (as a decimal number) on the first clock cycle after that reset edge, assuming no button press? (Scenario: The count is 5 and led shows the count, then rst_n is driven low for one clk edge and released.) The requirements do not say; what should happen? | readers (RDY-READ-02) |
| Q10 | requirement | Is led[7:0] equal to 0 while rst_n is low? (Scenario: The design powers up with rst_n held low for 4 cycles and btn low. Nothing else happens.) The requirements do not say; what should happen? | readers (RDY-READ-02) |
| Q11 | requirement | How many clk cycles pass between consecutive toggles of the blinking LED? (Scenario: Design runs at 100 MHz after reset with no button activity. Count the clk cycles between two consecutive LED toggles from the blink timer.) The requirements do not say; what should happen? | readers (RDY-READ-02) |
| Q12 | requirement | Does the count change? (Scenario: btn goes high for exactly 1 clk cycle (10 ns) and returns low, after being low for a long time.) The requirements do not say; what should happen? | readers (RDY-READ-02) |
| Q13 | requirement | What is the count after the button is released: 0, 1, or something that depends on the number of clock cycles held? (Scenario: btn is held high for 20 ms continuously, count starts at 0.) The requirements do not say; what should happen? | readers (RDY-READ-02) |
| Q14 | requirement | Does led[7:0] show the count, the toggled blink, or both? Which bits of led change? (Scenario: The blink timer expires on the same clock edge on which a valid button press increments the count from 3 to 4.) The requirements do not say; what should happen? | readers (RDY-READ-02) |
| Q15 | requirement | After reset release, is the blink timer restarted from zero and the LED off? (Scenario: The blink timer is at half of its period and the LED is on when rst_n is asserted for one cycle.) The requirements do not say; what should happen? | readers (RDY-READ-02) |
| Q16 | requirement | Is the count 0 after that edge? (Scenario: btn is high and counted as a press at the same clock edge rst_n is low.) The requirements do not say; what should happen? | readers (RDY-READ-02) |
| Q17 | requirement | How many increments of the count result? (Scenario: btn toggles 1,0,1,0 on four consecutive clk cycles (bounce) then stays high for 50 ms.) The requirements do not say; what should happen? | readers (RDY-READ-02) |
| Q18 | requirement | How many increments result: 1 or 2? (Scenario: btn is released and re-pressed within 1 ms (two presses 1 ms apart, each held 10 ms).) The requirements do not say; what should happen? | readers (RDY-READ-02) |
| Q19 | requirement | After two further accepted presses, what is led[7:0] as a decimal value? (Scenario: The count reaches 255 and another press arrives, then another one.) The requirements do not say; what should happen? | readers (RDY-READ-02) |
