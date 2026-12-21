# Brief 345: a shorter front-page README

The root `README.md` was 768 lines of long paragraphs and a 190-row status table. This folder holds the inventory of what the old page said and where each block went (the page is now about 165 lines, 103 visible with the drawers closed), plus the two small scripts that made and checked the move. Nothing was deleted: the long blocks were moved as written into `docs/project_details.md`, `docs/status.md` and `docs/access_and_private_parts.md`, with their relative links re-based.

## Records

- [inventory.md](inventory.md): one line per section or long paragraph of the old README, with where the same detail lives and the decision.
- [split_readme.py](split_readme.py): reads the old README from git (commit `ddf9c4738`) and writes the three moved documents; links are re-based by rule.
- [check_links.py](check_links.py): every relative link and heading anchor in the named Markdown files resolves (767 links checked in the four files, none bad).

## Reproduce

From the repository root: `python3 results/345_readme/check_links.py README.md docs/project_details.md docs/status.md docs/access_and_private_parts.md`. The split script is a one-off: re-running it rewrites the three documents from the old README and would drop later edits to them.

## Known gaps and limits

The link check covers relative links and heading anchors, not the external site links. The pass rate of the current agent (brief 333) is being measured and is not in the front page; the page points at the site's results page until a committed record exists.
