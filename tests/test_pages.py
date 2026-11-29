"""The review pages, checked as files: the about-button copy, the keys the pages use, and the house
rules for the new and changed pages (plan 03-SITE_DESIGN.md sections 3, 11 and 12).

No browser and no AWS: this reads web/ as text, so it runs in the normal test suite.
"""

from __future__ import annotations

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
NEW_PAGES = ("index.html", "review.html")


def _copy() -> dict[str, str]:
    """The ABOUT copy table in disclosure.js, read without running it."""
    src = (WEB / "disclosure.js").read_text(encoding="utf-8")
    block = src[src.index("var COPY = {"): src.index("window.ABOUT_COPY")]
    return dict(re.findall(r'^\s+([a-z_]+): "((?:[^"\\]|\\.)*)",?$', block, re.M))


def test_every_about_text_is_35_words_or_fewer():
    copy = _copy()
    assert len(copy) > 40, "the copy table was not parsed"
    long = {k: len(v.split()) for k, v in copy.items() if len(v.split()) > 35}
    assert not long, f"about text over 35 words: {long}"


def test_every_about_button_on_the_new_pages_has_copy():
    copy = _copy()
    used: set[str] = set()
    for page in NEW_PAGES:
        used |= set(re.findall(r'data-about="([a-z_]+)"', (WEB / page).read_text(encoding="utf-8")))
    for js in ("review.js", "landing.js"):
        used |= set(re.findall(r'window\.about\("([a-z_]+)"', (WEB / js).read_text(encoding="utf-8")))
    missing = sorted(used - set(copy))
    assert not missing, f"about buttons with no copy: {missing}"


def test_disclosure_never_sets_html():
    src = (WEB / "disclosure.js").read_text(encoding="utf-8")
    code = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    code = "\n".join(line for line in code.splitlines() if not line.strip().startswith("//"))
    assert "innerHTML" not in code
    assert 'role", "dialog' not in code and "role='dialog'" not in code


def test_the_tool_is_named_as_the_brief_says():
    for name in (*NEW_PAGES, "review.js", "landing.js", "disclosure.js"):
        text = (WEB / name).read_text(encoding="utf-8")
        assert "an AWS review" not in text, name
        assert "went straight to" not in text, name


def test_every_outage_on_the_review_page_is_labelled_simulated():
    html = (WEB / "review.html").read_text(encoding="utf-8")
    assert "The outage is injected in Tally's own code. AWS itself is running normally." in html
    js = (WEB / "review.js").read_text(encoding="utf-8")
    assert js.count('"Simulated outage."') >= 2, "both lanes say the outage is simulated"
    assert "(simulated)" in (WEB / "index.html").read_text(encoding="utf-8")


def test_a_failed_receipt_no_longer_reads_proving_was_off():
    app = (WEB / "app.js").read_text(encoding="utf-8")
    assert '? ["Proving was off"]' not in app
    assert "the proof service failed" in app
    assert 'HELD: ["held", "held"]' in app


def test_held_has_its_own_badge():
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    assert ".badge.held" in css
    common = (WEB / "common.js").read_text(encoding="utf-8")
    assert 'held: "◆"' in common
    assert "HELD" in (WEB / "prove.html").read_text(encoding="utf-8")


def test_the_landing_demonstration_uses_the_recorded_replies():
    """The three replies were recorded from /api/demo/outage (fault throttle) and /api/demo/recover.
    The held line is the one house.py writes; if that changes, the page must be re-recorded."""
    from tally.house import held_message

    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert held_message() in html.replace("&#39;", "'")
    assert "Yes. Yogurt credits as a meat alternate and 17 grams is under the 23 gram limit." in html
