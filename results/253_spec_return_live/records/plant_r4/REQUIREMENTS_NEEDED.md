# Requirements needed before this design can proceed

Requirements level: **standard** (from command line). The run stopped at the clarify stage; nothing was built.

A fix asked for by a gate conflicts with a stated requirement:

- REQ-09 (INIT sets the CRC state to 0xFFFFFFFF one clock after the write.) against the fix for RPT-LL-02 (pipeline): the fix adds registers inside a path, and the requirement says otherwise
- REQ-24 (INIT sets BYTE_COUNT to 0 one clock after the write.) against the fix for RPT-LL-02 (pipeline): the fix adds registers inside a path, and the requirement says otherwise
- REQ-25 (INIT sets BUSY_CYCLES to 0 one clock after the write.) against the fix for RPT-LL-02 (pipeline): the fix adds registers inside a path, and the requirement says otherwise
- REQ-27 (Writes to unmapped addresses change no register.) against the fix for RPT-LL-02 (pipeline): the fix adds registers inside a path, and the requirement says otherwise

Decide which gives way: change the requirement in the request, change the clock or the interface so the fix is not needed, or record a waiver in `requirements_waivers.yaml` with `requirement: <id>`.

Example waiver (`requirements_waivers.yaml`):

```yaml
waivers:
  - match: <question id or words of the question>
    value: agent's default accepted
    who: <your name>
    when: <YYYY-MM-DD>
    why: <the reason, at least a sentence>
```
