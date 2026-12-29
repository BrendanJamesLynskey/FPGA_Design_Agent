# Two sheets for the person who asked (`--customer-pages on`, brief 461; off by default)

A design can pass every test of its own bench although the bench never looks at something the customer asked for. This switch adds two printed pages and one step
between them. **It is not a gate**: it stops no run and changes no design, and the Verifier and its bench are as they were.

```
python -m agent run spec.md --interview on --customer-pages on
```

| Page | When | What it says |
|---|---|---|
| 1 | stage 0 has passed, nothing is built | each requirement line with the customer's own words it rests on (R the request, A1, A2, ... the answers), its check in plain words, and what the check must catch; what needs a decision; what the engineer assumed; what is not on the table |
| 2 | stage 2 has passed, and again after every later stage | for each settled line the result in the words of [traceability.md](traceability.md#what-a-passed-test-is-called) (shown, not shown to fail, partly checked), whether the design's bench was shown to fail when the line was broken on purpose, the same for the smallest fault, and what was not run |

They are in `<run>/customer_pages/`: `page1.html` and `page2.html` (made for one A4 sheet each; the type gets smaller, down to 7 pt, and page 2 shortens the descriptions of
the faults before that), the same as `.md`, and `page2.json` with everything in full.

## Page 1

One model call writes the lines from the request and the customer's answers; code checks them and prints the page. Every quote must stand in the customer's words, character by
character. A settled line without such a quote, or without a check, is taken off the table **and listed under it**, as is whatever was merged or left out for length. Two passages
of the customer's that contradict each other are never settled by the agent: both are quoted under "Needs your decision". That a contradiction is found depends on the model.

**The page writer's words settle nothing that is on record** (brief 485). Code puts these on the page from the interview's record (`answers_kept.json`), `spec.yaml` and the
board's pin file, whatever the model wrote:

- each default that nobody confirmed, as a row of its own under "Assumed", the high-risk ones first; low-risk ones are listed under the table;
- the package pins; a pin the writer gives otherwise is put right, unless the customer's own words name it;
- each question the specification leaves open with no proposal, as a decision; and, where the sheet holds it, the specification's own list of assumptions.

What the writer assumed about the same points is replaced, and both texts are kept (`disagreements` in the page's record, `customer_page1_figures` in the run's log). What it
assumed beyond the record stays, marked as its own proposal. Likeness of words decides which is which, so a proposal can stand beside a record it contradicts in other words.

**With a person as customer** (`--interview on`) the run pauses. `approve` signs the page; `edit` with a note asks for changes; any other reply is asked again. The note joins the record of the customer's answers,
stage 0 runs again (it counts as a visit), and a second version is shown. A line that did not change keeps its number. **With a simulated customer, or none,** the page is stored,
says "Not signed by a person", and the run goes on. The name of a signer is as given and not verified.

## Each line is broken on purpose

For each settled line that a simulation can judge ([fault_step.py](../agent/graph/fault_step.py)):

1. **The design's bench is hashed**, and runs once on a copy of the delivered design. It must pass there.
2. **A fault is made in a copy of the RTL.** By code, where the line's number or comparison stands in one place; else by a model that is given the line, the RTL and the interface,
   and never the bench. Every edit it writes must be applied; one that cannot be is an error and is not left out quietly.
3. **The same input sequence runs on both designs** and every port is recorded on every clock ([witness.py](../flow/witness.py)). No difference: the fault does not count.
4. **A fresh model call**, which sees neither design nor what the fault was meant to be, says whether the recorded difference breaks the line. Only a "yes" counts.
5. **The design's own bench runs on the faulty copy**, all its seeds, stopping at the first failure.

A line with a time, a count, a temperature, a limit or a wait gets a **second, smallest fault** after all the first ones: one clock, one count, one long wait. Checks that are too loose show there.
A line about a pin, a clock period or a default value is compared with the design's files, and the comparison is tried on text with that figure changed.

| On page 2 | It means |
|---|---|
| yes | a counted fault, and a stored run of the design's bench on it in which a test failed. The test's name is under Result |
| yes, by comparison only | a line about a figure in the files: the comparison fails when that figure is changed. No simulation stands behind it, and it says less than the "yes" above |
| NOT SHOWN | a counted fault, and every test still passed. The bench does not check this, or too loosely |
| no fault made | two tries gave no fault that builds, shows at the ports and clearly breaks the line |
| not tried | by name, with the reason: a limit, the model gave no answer, the question could not be sent, only a board can show it, the bench did not pass on the copy, the step itself failed (then no row counts, also none found before) |
| void | the line, the design or the bench changed since. The row counts again when stage 2 has passed again |

The rows are worked out from the stored records each time the page is written, also when a later stage fails or the run stops. "The design" is `rtl/` and `data/`, "the bench" is
`tests/`, `verif/` and `model.py`; a change of `spec.yaml` or `design.xdc` alone voids no row of a simulation. A bench that runs into its time limit on a fault is not a "yes".

**Shown, in part.** A line often says more than one thing, and one fault breaks one of them. The result says which outputs were broken and which were not ("shown in part"), or
that the record does not tell ("shown for some of the line"). [line_claims.py](../flow/line_claims.py) works it out from the line's words, cut at each joining word, and from the
output that differs first in the two recordings; no model is asked. It errs to one side: a line can read "for some of the line" although one fault broke all of it. Where the bench noticed the first fault and not the smallest, the result says so
("shown, but not for the smallest fault").

**Asked to confirm.** Where the last message of a role asks the customer to confirm something, page 2 prints the passage (page 1, when the role is the writer of the specification).
It is found by its words, so a request put in another way is missed.

**Limits**, for the whole run, each set with `--customer-pages-limit NAME=N`: `calls` 90, `simulations` 160, `minutes` 300. At a limit the lines that are left read "not tried". The
step's calls count in the run's tokens and cost, so a cost or token limit set for the run is reached sooner; its turns and its time are not taken from the stages. Page 1 takes one to three calls and the reading of open points one, beside the limit.

## One claim at a time (`--claims split`, brief 492; off by default)

"If no pulse comes for 3 seconds, stop the pump and raise the alarm" makes two claims. Linked as one sentence, a fault in one of them says nothing certain about any requirement.
With `--customer-pages on --claims split`:

- When the interview has ended and before any RTL, each sentence with several claims is **cut into linked statements** (`CUST-19a`, `CUST-19b`), each with the exact words it rests on.
  A model proposes the cut and [customer_ledger.py](../flow/customer_ledger.py) decides: the pieces stand in the customer's words, no word but a joining one is lost, a condition
  stays with all it governs, so a figure keeps its case. A refused cut is put back to the model once; then the sentence stays whole, and the ledger says why. The entries of the
  ledger and their ids do not change, and a resumed run keeps its cuts.
- **Requirements link to the pieces.** A model says which; code takes only pieces of the sentence already linked, and keeps the link to the whole sentence where a figure would be lost.
- When a line was broken on purpose, **a fresh reader sees the recordings only** and says of each statement and each requirement behind the line whether it was broken. A line is
  "shown" when all of its statements were, else "in part", with the words. A requirement is "shown" when a test that names it failed on a fault that broke its own statements and
  itself, whole; the output that moved first and the customer's figures must not speak against it. What code already knows to be unbroken, the reader cannot lift.
- Both pages count by statement: how many your words hold, how many stand on the page, how many were broken and noticed.

Tried on the stored records of finished designs, no new run: for the elevator the requirements shown went from 0 to 3 of 30, for the pump guard from 4 to 8 of 30; each new one was
read against its recordings and holds. The reader is a model: its word is kept beside the recordings (`faults/<line>/claims.json`).

## The agent's own choices (`--claims choices`, brief 492; off by default)

What nobody answered, the agent settles itself, also after a reply of "not specified". Such a choice can undercut an answer to another question. With this switch each one (defaults,
values of the second round, the specification's assumptions, and what the writer of page 1 assumes) is held against the request and every answer: **is there a situation in which
both cannot hold?** ([own_choices.py](../agent/graph/own_choices.py)). A finding must quote the customer (code checks the quote), name the situation, and be confirmed by a second reader. Then

- a value that fits all of the customer's words takes the old one's place, and the writer of the specification is told, once in a run and only while two visits are left;
- otherwise the point stands under "Needs your decision", with the quote and the situation.

An answer is never changed and no run is stopped. On twenty planted choices that undercut an answer or the request, and twenty twins that do not, written by an author who had not seen
the code or the prompts, 19 were found and no twin was flagged; on the 120 unplanted choices of ten other requests it spoke twice. That a requirement written for the old value
follows the new one is left to the writer of the specification, and is not checked.

`--claims on` is both. The calls are the pages' own, beside the limit of the fault step: up to five before the build, one for page 1, and one for each line that was broken.

## What it does not do

- "yes" proves that the bench can fail there. It does not prove that the line was understood rightly, or that every fault would be noticed.
- The faults show what one model thinks of. A line is broken once or twice, not in every way.
- It needs all three services and a SystemVerilog design whose `spec.yaml` lists its ports and a clock, and says clearly which port is the reset or that there is none; else the step reads "not run" with the reason. It is refused with `--hier on`, `--soc on` and `--concurrency on`, which were not
  tried with it, and with `--switch-off answers_kept` when a person is the customer. Input sequences drive one clock, at a period of 10 ns.
- The Navigator does not offer the switch: its Live page cannot take the signature yet. The prompts are private and in the pinned knowledge commit; where they cannot be read, a run with the switch is refused at the start.
- The whole flow has run live with `--customer-pages on` once, on a private request, to the end of stage 2; `--claims` has only been tried on stored records.

Tests: [test_461_customer_pages.py](../agent/tests/test_461_customer_pages.py) cuts each connection that a "yes" rests on; [test_461_shown_rtl.py](../agent/tests/test_461_shown_rtl.py) runs the
graph with real Icarus simulations and scripted stand-ins for every model; [test_485_pages_from_records.py](../agent/tests/test_485_pages_from_records.py) holds the pages and the
report to the records, with planted cases that must not read "shown"; [test_492_claims.py](../agent/tests/test_492_claims.py) holds the cuts, the links and the agent's own choices.
