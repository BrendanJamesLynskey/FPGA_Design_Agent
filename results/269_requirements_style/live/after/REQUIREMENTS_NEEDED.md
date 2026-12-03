# Requirements needed before this design can proceed

Requirements readiness stopped: no answer was available for the open questions. Nothing was built.

Answer each question in `requirements_answers.yaml` (`Q1: <your answer>`, or `Q1: {answer: ..., who: ...}`), then run again; or answer through the interview.

| Id | Topic | Question | Where it came from |
|---|---|---|---|
| Q1 | requirement | Please restate REQ-01 so that one statement can be checked: say what a check can measure, for example a value, a count of clocks or an exact behaviour | code (RDY-CLEAR-01) |
| Q2 | requirement | Please restate REQ-02 so that one statement can be checked: say what a check can measure, for example a value, a count of clocks or an exact behaviour | code (RDY-CLEAR-01) |
| Q3 | requirement | Please restate REQ-05 so that one statement can be checked: say what a check can measure, for example a value, a count of clocks or an exact behaviour | code (RDY-CLEAR-01) |
| Q4 | throughput and latency | What blink rate is required: the toggle interval or frequency, in ms or Hz, and so how many clk cycles does the blink timer count? | reviewer (RDY-REV-01) |
| Q5 | numeric formats | What does the count count (button presses, blink toggles, or something else), and when it reaches its maximum should it saturate, wrap or stop? | reviewer (RDY-REV-01) |
| Q6 | error and back-pressure | What should a button press do (increment the count, reset it, something else), what is the debounce time, and is btn active high or active low? | reviewer (RDY-REV-01) |
| Q7 | I/O standards and board pins | Is the blinking LED one bit of led[7:0] (which one) with the count on the others, or does the count occupy all 8 bits and the blink appear elsewhere? Are the LEDs active high? | reviewer (RDY-REV-01) |
| Q8 | requirement | What does led show after the press? (Scenario: The count is 254 and a valid button press arrives.) Two careful readers of the requirements disagree about this; what is the intended behaviour? | readers (RDY-READ-01) |
| Q9 | requirement | What value does led show on the first clock cycle after the edge where rst_n was sampled low? (Scenario: The count is 5 and led shows the count, then rst_n is held low for one clock edge (synchronous reset) and released.) The requirements do not say; what should happen? | readers (RDY-READ-02) |
| Q10 | requirement | How many clk cycles pass between consecutive toggles of the blink LED (the blink timer period)? (Scenario: After reset, a tester measures the time between consecutive LED toggles at 100 MHz.) The requirements do not say; what should happen? | readers (RDY-READ-02) |
| Q11 | requirement | Is this treated as a valid button press that changes the count? (Scenario: btn goes high for exactly 1 clk cycle (10 ns) and then returns low, with no other activity.) The requirements do not say; what should happen? | readers (RDY-READ-02) |
| Q12 | requirement | How many times does the count increment? (Scenario: btn is held high continuously for 50 ms with no bounce.) The requirements do not say; what should happen? | readers (RDY-READ-02) |
| Q13 | requirement | How many count increments result? (Scenario: btn bounces: high 2 cycles, low 3 cycles, high 2 cycles, low 3 cycles, then high stably for 1 ms.) The requirements do not say; what should happen? | readers (RDY-READ-02) |
| Q14 | requirement | Does the count increment after reset is released because of the still-held button? (Scenario: btn is held high and rst_n is asserted for one cycle while btn remains high afterward.) The requirements do not say; what should happen? | readers (RDY-READ-02) |
| Q15 | requirement | Is the press counted? (Scenario: rst_n is low on the same clock edge on which btn is first sampled high.) The requirements do not say; what should happen? | readers (RDY-READ-02) |
