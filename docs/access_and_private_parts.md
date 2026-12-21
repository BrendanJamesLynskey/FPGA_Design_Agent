# Access key, private prompts and changing a gate

Moved from the front page [README](../README.md) as written (brief 345).

## Access key

While the agent is developed it refuses to start without an access key (see [agent/access/README.md](../agent/access/README.md)).
The key keeps casual users of a checkout from running the agent; it does not stop anyone who edits the code, and the
licence is what forbids that. The gate is **armed**: `agent/access/keys.json` is committed (since 2026-11-17), so even
`python -m agent --help` exits with status 2 until a key is set. To set up your own key: copy [.env.example](../.env.example) to `.env` (git-ignored) and put the key you were given after `FDA_ACCESS_KEY=`.

## Changing a gate (brief 342)

A change to `flow/gates*`, `flow/customer_ledger.py`, `flow/traceability.py`, `agent/graph/stages.py`, `_node_gate` or the recorder is replayed over every kept run before any live
run: write an `--expect` file naming the verdicts you predict will change, run `python -m flow.gate_replay --expect <file>`, and attach the output to the PR. The replay needs the
kept run folders, so it is a local pre-merge step (CI runs the tool's own tests on a synthetic run). See [docs/gate_replay.md](gate_replay.md).

## Private prompts (brief 99)

The agent's prompt text lives in the private knowledge repository and is read through
`agent.core.prompts.load(name)` ([agent/core/prompts.py](../agent/core/prompts.py)). This repository holds only the pin (the
private commit and the SHA-256 of its prompt manifest, [agent/core/prompts_pin.json](../agent/core/prompts_pin.json)). A prompt
that cannot be read stops the run; there is no committed copy to fall back on. CI fetches the pinned prompts with a
read-only token; a fork pull request has no token, so the tests that need prompts skip there with a notice and every
other pull request fails if the token is missing. Status and order: [docs/private_parts_plan.md](private_parts_plan.md).
The prompts, the model contract and the closure playbook texts have moved; run records keep hashes, not prompt text; a CI test fails if a tracked file, or a member of a tracked archive (.tar.gz, .gz, .zip), holds 12 consecutive words of a private prompt; benchmark run archives live in the private repository and leave a pointer with their SHA-256. Earlier versions remain in git history.
