# Requirement-writing rules and EARS patterns: FDA-REQ-STYLE v1.1

**FDA-REQ-STYLE v1.1** (2026-12-04, brief 277; v1.0 was brief 269 of 2026-12-03). Ten advisory rules, `REQ-STYLE-01` to `REQ-STYLE-10`, checked by code over a design's requirements, and the EARS pattern of each requirement. The
machine-readable copy is [flow/req_style_rules.yaml](../flow/req_style_rules.yaml); the checker is [flow/req_style.py](../flow/req_style.py) (no model); the knowledge-bank skill is
`procedures/requirements-review/requirement-writing-rules`. It sits beside the HDL coding standard ([hdl_coding_standard.md](hdl_coding_standard.md)), which is about the RTL; this is about the sentences the RTL is
built from. Measured: [results/269_requirements_style](../results/269_requirements_style/README.md) (v1.0) and [results/277_req_style_recall](../results/277_req_style_recall/README.md) (v1.1, on a fresh sample).

## Sources, and what is not claimed

- The UNSW "Requirements Writing" course on Coursera, which follows the INCOSE Guide to Writing Requirements. The rules below are its rules in our own words.
- The EARS patterns: Mavin, Wilkinson, Harwood and Novak, "Easy Approach to Requirements Syntax", RE'09, doi 10.1109/RE.2009.9, and the free guide at alistairmavin.com/ears.
- The INCOSE guide is members-only and was not read. **FPGA Force does not claim conformance with the INCOSE Guide to Writing Requirements.** It checks ten rules that the public course teaches, and says
  where each comes from.

## The rules

| Rule | Finds | Fix |
|---|---|---|
| REQ-STYLE-01 | a vague or superfluous word (a weak modal, "fast", "adequate", "basically", and from v1.1 a size word with no number: "small", "large", "big", "short", "tiny", "huge", "slight", "slightly", "minor", "major", "enough", "excessive", "excessively", "too"; "rather than" and the preposition "about" are not vague, "about 10" is); words that are exact in some sentences and vague in others ("valid", "support") are listed as doubtful and judged by the reviewer's model | a value, a count of clocks, an exact behaviour |
| REQ-STYLE-02 | an escape clause or an unbounded list ("where possible", "as appropriate", "etc.", "such as") | state when it holds, or list every case |
| REQ-STYLE-03 | "and/or" | write both, either, or exactly one |
| REQ-STYLE-04 | a compound statement (two responses: a second verb after "and", a semicolon, a second sentence) | one requirement for each response |
| REQ-STYLE-05 | a number with no unit and no thing counted | write the unit |
| REQ-STYLE-06 | a measured quantity (a frequency, a time, a voltage, a percentage) with no range or tolerance | add the bound |
| REQ-STYLE-07 | a pronoun ("it", "its", "they", "this"; an all-caps name such as `IT` is not one) | repeat the noun |
| REQ-STYLE-08 | a negative requirement ("shall not", "never", "cannot", "does not", and from v1.1 "no X", "nothing", "none" and "not" before a verb; a numeric bound such as "no more than 3" is not one) | say what must happen |
| REQ-STYLE-09 | a cross-reference in place of the content ("see section 4", "as in REQ-07", a file name) | write the content in |
| REQ-STYLE-10 | no verification method (test, analysis, inspection, demonstration) | name the method |

Text in `code` ticks or in double quotes is a name and is not read as words. A number that is a parameter value (`W = 8`), a hexadecimal or sized literal, an index, a version, a bare 0 or 1, or a number followed by the thing it counts
("13 faults", "a 16-bit word") is not a quantity; from v1.1 neither is a setting in a list of parameter values (`lerp: 2; poly2: 3`, `W in 8, 12`, `{8, 16}`).

## Advisory, and what happens to a finding

A finding is **a question to the user**, never a refusal, and never an edit. In stage 0 of a run (`agent/graph/readiness.py`, round 1) each finding becomes an advisory question (not blocking: the gate's freeze does not wait for it),
at most three for one requirement and eight for a run, put to whoever answers the interview. A requirement is changed only by an answer: a free-text answer goes to the amender like every other answer, and nothing is rewritten silently.
A finding the user declines stays a finding in `build/requirements/readiness.json` and in `REQUIREMENTS_READINESS.md`.

## Model judgement, only where code cannot decide

Code cannot say whether "valid" is vague in a given sentence. The doubtful words of a requirement go, with their sentence, to the reviewer's model (the `reqreview` purpose) in one call, whose private prompt is
`graph/readiness/style_judge_*`. The reply is checked in code (a word or an id nobody asked about is dropped) and a word judged vague becomes one more advisory question. Without the prompt at the pinned knowledge commit, or without a model
(`LLMs.style` is unset), the call is not made and the round record says so.

## EARS patterns

The pattern is read from the leading trigger clauses: **ubiquitous** (none), **state** (While or During), **event** (When, Whenever, Upon), **option** (Where), **unwanted** (If ... then) and **complex** (more than one). A statement whose condition
follows its response ("DONE pulses when a frame ends") is out of EARS shape. For one trailing condition in one sentence (no second clause, balanced brackets) the interview **offers** the rewrite ("When a frame ends, the core shall pulse DONE.");
a yes applies exactly that text and records `style_rewrite` on the requirement, a no keeps it as written, and any other answer is an ordinary answer. The generated `docs/REQUIREMENTS.md` ([agent.md](agent.md), generated documents) shows each requirement's EARS
pattern, acceptance criterion (the row's `acceptance` field, "not stated" when there is none) and verification method side by side.

## Use

```
python -m flow.req_style designs/t1_dimmer_counter          # the findings and the EARS pattern of each requirement
python -m flow.req_style --corpus --json out.json           # every committed design's requirements (designs, arith, showcase, ip_lib)
python -m agent.graph.readiness <design>                    # stage 0 only; the style questions are in round 1
```

## What it does not do

It does not claim INCOSE conformance, and does not check the other GtWR rules (for example "one thought", acronyms defined, terms used consistently, a requirement that states a solution). It judges words and punctuation, not meaning: a long
data-path statement can break several rules and be sound, and a short one can pass all ten and be wrong. The vague-word rule knows a closed list and misses a vague word that is not on it ("light", "handled", "unsafe" go to the model judge as doubtful words or nowhere); the unit rule cannot tell a
dimensionless ratio, a brief number or a version from a count; "this requirement" is read as a pronoun. Existing frozen specifications are not rewritten. See the results folder for the measured agreement with hand labels and the limits of that measurement.
