"""Brief 345: move the long blocks of the old root README (commit ddf9c4738) into docs/, as written, with relative links re-based.
Usage: python3 results/345_readme/split_readme.py   (run once from the repo root; the old README is read from git)"""
import re, subprocess
from pathlib import Path

OLD = subprocess.run(["git", "show", "ddf9c4738:README.md"], capture_output=True, text=True, check=True).stdout.split("\n")
L = lambda a, b: OLD[a - 1:b]            # 1-based, inclusive
ANCHOR_MOVED = {"#access-key": "access_and_private_parts.md#access-key",
                "#private-prompts-brief-99": "access_and_private_parts.md#private-prompts-brief-99"}
LINK = re.compile(r"\]\(([^)\s]+)((?:\s+\"[^\"]*\")?)\)")


def rebase(target):
    if target.startswith(("http://", "https://", "mailto:")):
        return target
    if target.startswith("#"):
        return ANCHOR_MOVED.get(target, target)
    return target[5:] if target.startswith("docs/") else "../" + target


def fix(lines):
    out, fence = [], False
    for ln in lines:
        if ln.startswith("```"):
            fence = not fence
        out.append(ln if fence or ln.startswith("```") else LINK.sub(lambda m: "](" + rebase(m.group(1)) + m.group(2) + ")", ln))
    return out


def write(path, lines):
    Path(path).write_text("\n".join(lines).rstrip("\n") + "\n")


promote = lambda ls: [("## " + l[4:]) if l.startswith("### ") else l for l in ls]

details = ["# Project details", "",
           "The long sections of the front page [README](../README.md), moved here as written (brief 345) so that the front page can be short. Nothing was removed; the numbers and",
           "the links are the ones the README carried. The status of every brief is in [status.md](status.md); the access key and the private prompts are in",
           "[access_and_private_parts.md](access_and_private_parts.md).", "",
           "## What the front page used to say first", ""]
details += L(39, 41) + [""] + L(43, 81) + [""]
details += L(83, 144) + [""]          # command table + the flow
details += L(146, 448)                 # F0A ... Reproduce
details += [""] + L(450, 546)          # Layout
write("docs/project_details.md", details[:7] + fix(details[7:]))

status = ["# Status of each brief", "",
          "The table that used to be on the front page [README](../README.md) (moved here by brief 345, rows unchanged). Briefs add their row here.", ""]
status += L(550, 744)
write("docs/status.md", status[:4] + fix(status[4:]))

access = ["# Access key, private prompts and changing a gate", "",
          "Moved from the front page [README](../README.md) as written (brief 345).", ""] + promote(L(754, 775))
write("docs/access_and_private_parts.md", access[:4] + fix(access[4:]))
print("written")
