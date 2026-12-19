"""The READMEs and cookbooks link to each other: every link and table-of-contents entry must lead somewhere."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BOOKS = sorted((ROOT / "docs" / "cookbook").glob("*.md"))
PAGES = [p for p in (ROOT / "README.md", ROOT / "README.de.md") if p.is_file()] + BOOKS
pytestmark = pytest.mark.skipif(not BOOKS, reason="the documentation is not in this image")


def anchors(text: str) -> set:
    """The names GitHub gives the headings."""
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    return {re.sub(r"[^\w\- ]", "", h.strip().lower()).replace(" ", "-") for h in re.findall(r"^#{1,6} (.+)$", text, re.M)}


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_every_link_leads_somewhere(page):
    text = page.read_text()
    for target in re.findall(r'\]\(([^)\s]+)\)|(?:href|src)="([^"]+)"', text):
        link = target[0] or target[1]
        if link.startswith(("http://", "https://")):
            continue
        file, _, anchor = link.partition("#")
        found = (page.parent / file).resolve() if file else page
        assert found.exists(), f"{page.name}: {link}"
        if anchor:
            assert anchor in anchors(found.read_text()), f"{page.name}: {link}"


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_every_page_has_both_languages_and_a_table_of_contents(page):
    german = page.name.endswith(".de.md")
    other = page.with_name(page.name.replace(".de.md", ".md") if german else page.name[:-3] + ".de.md")
    text = page.read_text()
    assert other.is_file() and f'href="{other.name}"' in text
    assert len(re.findall(r"^- \[[^]]+\]\(#", text, re.M)) >= 3
