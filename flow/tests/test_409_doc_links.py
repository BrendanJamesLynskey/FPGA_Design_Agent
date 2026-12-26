"""Brief 409: a relative link in docs/ that points at nothing fails doccheck."""
from __future__ import annotations

from flow import doccheck


def test_a_dead_link_is_named_and_code_is_skipped(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "there.md").write_text("x")
    (docs / "a.md").write_text("[ok](there.md#part) [web](https://example.org) [`name`](gone.md)\n`[in code](no.md)`\n```\n[block](no.md)\n```\n")
    assert doccheck.dead_links(docs) == ["docs/a.md: dead link gone.md"]


def test_the_docs_folder_has_no_dead_link():
    assert doccheck.dead_links() == []
