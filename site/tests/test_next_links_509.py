"""Brief 509: the last words of a page send the reader on, never back: the sentence at the foot names the page its arrow names."""
import re
import sys
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SITE))
import build  # noqa: E402

ORDER = [p[0] for p in build.PAGES]


def foot(text: str) -> list:
    """The site's own pages linked from the closing block ("Next: ..." or "Where to go next"), in order; None if there is no such block."""
    m = re.search(r'<p class="next">.*?</p>', text, re.S) or re.search(r'id="next".*?(?=<div class="pager">|<footer|<h2|<table)', text, re.S)
    return [h for h in re.findall(r'href="([\w-]+\.html)(?:#[^"]*)?"', m[0])] if m else None


@pytest.mark.parametrize("i", range(len(ORDER)), ids=ORDER)
def test_the_foot_of_a_page_leads_on(i):
    text = (SITE / "public" / ORDER[i]).read_text()
    pager = re.search(r'<div class="pager">.*?</div>', text, re.S)[0]
    links = foot(text)
    if i + 1 == len(ORDER):
        assert "&rarr;" not in pager and links == ["index.html"]
        return
    assert f'href="{ORDER[i + 1]}"' in pager
    if links:
        assert links[0] == ORDER[i + 1], "the sentence and the arrow name different pages"
        assert all(ORDER.index(h) > i for h in links), "a link at the foot goes back"


def test_the_menu_lists_the_pages_in_reading_order():
    assert ["index.html"] + [f for _, g in build.NAV_GROUPS for f in g] == ORDER
