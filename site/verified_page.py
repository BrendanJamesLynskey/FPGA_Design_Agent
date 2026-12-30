"""site/verified.html (brief 144): the body of the 'What "verified" has to mean here' page, drawn from site/data/verified.json."""
from __future__ import annotations

import html

from story_page import REPO

E = html.escape
STATE = {"met": "met", "unmet": "not met", "not_measured": "not yet measured (counts as not met)"}
KIND = {"designs": "design", "arith": "arithmetic function", "ip_lib": "IP-library entry"}


def link(path: str, text: str) -> str:
    return f'<a class="evsrc" href="{REPO}/blob/main/{E(path)}">{E(text)}</a>'


def panel(r: dict | None) -> str:
    """The verification panel of one design on the Traceability page: its label, the criteria, and a link to the record."""
    if not r:
        return ""
    rows = "".join(f'<li><b>{E(k["title"])}</b>: {E(STATE[k["state"]])}. <span class="muted small">{E(k["detail"])}</span></li>' for k in r["criteria"])
    return (f'<div class="panel" id="{E(r["name"])}-verified"><p class="eyebrow">Verification record</p><p><b>{E(r["label"][0].upper() + r["label"][1:])}.</b> '
            f'{link(r["path"] + "/VERIFIED.md", "VERIFIED.md")} lists every requirement, its evidence, who agreed it, the limits and the hash of every file it covers.</p>'
            f'<details class="more"><summary>What was checked for the label</summary><ul>{rows}</ul></details></div>')


def _standing(b: dict) -> str:
    import pictures
    assert b["verified"] == 0 and b["verified_except"], "the opening line says that nothing has earned the full label yet"
    return pictures.bars([("Verified", b["verified"]), ("Verified, except a stated list", b["verified_except"]), ("Not verified", b["not_verified"]), ("Not assessed: no requirements recorded", b["not_assessed"])],
                         "Products by label", "Every design, arithmetic function and library block, by the label it has today. Most have no recorded requirements yet, so they are not judged at all.")


def body(S: dict) -> str:
    C = S["content"]
    recs = C["records"]
    withplan = [r for r in recs if r["label_kind"] != "not_assessed"]
    without = [r for r in recs if r["label_kind"] == "not_assessed"]
    out = ['<p class="eyebrow">The verified label</p><h1>What &ldquo;verified&rdquo; has to mean here</h1>',
           '<p class="lede">Each design here has a record of what was checked, who agreed the requirements and where the evidence stops. A general coding agent built them, except one recorded as written by hand; none is by FPGA Force\'s own agent. '
           'Code works out the label on top, and it says <i>verified</i> only when every criterion is met. Nothing here has earned that yet.</p>',
           '<p class="lede">Evidence for a requirement is a passing check that names it; naming is not yet proof that the check tests it.</p>',
           _standing(C["by_label"]),
           '<details class="more"><summary>What the record holds, and how the label is worked out</summary><p>Every design, arithmetic function and IP-library entry in the project has a verification record: a generated, hash-pinned statement of what '
           'is verified, who agreed the requirements, which evidence covers each one, how fresh it is and where it stops. The label on top is computed, never typed, '
           'and it is earned only when every criterion below is met. Otherwise it says <i>verified except</i> and names what is missing.</p></details>',
           '<h2>The label</h2><div class="tablewrap" tabindex="0"><table class="mx"><thead><tr><th scope="col">Label</th><th scope="col">When</th></tr></thead><tbody>'
           '<tr><th scope="row">verified</th><td>every criterion is met</td></tr>'
           '<tr><th scope="row">verified except: &hellip;</th><td>at least one requirement is verified, none fails, and the listed criteria are not met</td></tr>'
           '<tr><th scope="row">not verified: &hellip;</th><td>a requirement fails, or no requirement has passing evidence</td></tr>'
           '<tr><th scope="row">not assessed</th><td>no requirements are recorded for it yet, so nothing is traced to a requirement; its own declared status is quoted apart from the label</td></tr>'
           '</tbody></table></div>',
           '<h2>The criteria</h2><ol>' + "".join(f"<li>{E(c['title'])}</li>" for c in C["criteria"]) + '</ol>',
           '<p>A criterion whose evidence has not been measured yet is shown as <i>not yet measured</i> and counts as not met: a label never claims what was not measured. '
           'The method-mix, mutation, formal-rigour and fresh-run criteria are being added by the verification improvements the owner approved on 2026-11-21, '
           'so the lists below get shorter as they land.</p>',
           '<h2>What &ldquo;verified&rdquo; never means</h2><ul>' + "".join(f"<li>{E(x)}</li>" for x in C["limits"]) + '</ul>',
           '<h2>Where each product stands</h2><p>The label, the requirements and who agreed them, product by product.</p>']
    rows = "".join(f'<tr><th scope="row">{link(r["path"] + "/VERIFIED.md", r["path"])}</th><td>{E(KIND[r["kind"]])}</td><td>{E(r["label"])}</td>'
                   f'<td>{r["counts"].get("requirements", 0)}</td><td>{r["counts"].get("verified", 0)}</td>'
                   f'<td>{r["counts"].get("agreed_human", 0)} human, {r["counts"].get("agreed_delegated", 0)} delegated</td></tr>' for r in withplan)
    out.append('<div class="tablewrap" tabindex="0"><table class="mx"><thead><tr><th scope="col">Product</th><th scope="col">Kind</th><th scope="col">Label</th>'
               '<th scope="col">Requirements</th><th scope="col">With passing evidence</th><th scope="col">Agreed</th></tr></thead>'
               f'<tbody>{rows}</tbody></table></div>')
    if without:
        items = "".join(f'<li>{link(r["path"] + "/VERIFIED.md", r["path"])} ({E(KIND[r["kind"]])})</li>' for r in without)
        out.append(f'<details class="more"><summary>Products with no requirements recorded yet</summary><ul>{items}</ul></details>')
    out.append(f'<p>Definition: <a href="{REPO}/blob/main/docs/verified.md">docs/verified.md</a>. Generator: {link("flow/verified.py", "flow/verified.py")}, '
               'which reads the traceability collector; the specification-to-evidence matrices are on the <a href="traceability.html">Traceability</a> page.</p>')
    out.append('<h2 id="next">Where to go next</h2><p><a href="flow-notes.html">Beyond the flow</a> shows where Vivado run from a script does less than a careful engineer would, and what the environment adds.</p>')
    return "".join(out)
