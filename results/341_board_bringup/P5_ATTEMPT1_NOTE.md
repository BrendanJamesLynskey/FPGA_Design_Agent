# 341 note: p5 (async FIFO) run 5, attempt 1: stopped at stage 2 by the customer gate (not the pause)

Pre-registration: [PREREG.md](PREREG.md) (commit `9795bb95d`). Run script: [run_one.sh](run_one.sh). Records: `p5_async_fifo/run5/`.

## Headline

- **The run did not reach the stage 9 pause, so no bitstream exists and the KR260 bring-up cannot be prepared from it yet.** Primary measure: 0 of 1 (326 r4 reached the pause).
- It stopped at stage 2 on its sixth visit ("visited more than 5 times; the same failure on 3 consecutive visits"). Every failing line is a customer requirement whose only failing evidence is `post_route:setup` ("gate post_route:setup = None"), which cannot exist at stage 2 (no implementation has run). REQ-01, REQ-02, REQ-32, REQ-33, REQ-34 and REQ-36 failed this way; the stage-2 build itself was clean (`build/base/gates.json` `pass: true`).
- This is the gate-deferral defect described in brief 340 (found in 338's p6 run), not a design fault, so under the PREREG no second attempt is made until 340's fix is on main.
- Settings and agent as 326 r4 (main `8c1128f6b`, which does not include 340's fix). Stage visits 0:2, 1:2, 2:6; wall 52 min (3125 s); 6.05 USD Claude Code plan estimate (not a bill); usage 79 to 80 %; Vivado scope peak 1.25 GiB sampled (20 s sampler, not the build peak); `apiKeySource` none on every call. Slot 1 held 17:33 to 18:34 UTC on 19 Dec.
- n = 1.
