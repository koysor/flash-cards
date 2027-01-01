"""What search engines and link previews read (``flash_cards/seo.py``)."""

import json
import re

import pytest

from flash_cards import create_app, seo
from flash_cards.config import load_site
from flash_cards.static_site import build

CARD = "algebra/quadratic-equation"
PREFIX = "/cards/demo"
BASE = "https://example.com"


@pytest.mark.parametrize(
    "fragment, expected",
    [
        (r"<p>The slope $\beta_1$ is <em>fixed</em>.</p>", "The slope β_1 is fixed."),
        (r"Area $\pi r^2$, root $\sqrt{b^2 - 4ac}$", "Area π r², root √(b² - 4ac)"),
        (r"$$\frac{1}{2} \sum_{i=1}^{n} x_i$$", "1/2 ∑_(i=1)ⁿ x_i"),
        (r"$\frac{\partial V}{\partial S}$", "(∂V)/(∂S)"),
        (r"$\mathbb{E}[X] \le \text{VaR}_{95\%}$", "E[X] ≤ VaR_95%"),
        (r"$e^{-rT}$ and $A^\top$", "e^(-rT) and Aᵀ"),
        (r"Costs $5 today and $10 later", "Costs $5 today and $10 later"),
        (r"A \$400M debt", "A $400M debt"),
        ("P&amp;L &lt; 0", "P&L < 0"),
        (r"$\begin{pmatrix}a \\ b\end{pmatrix}$", "(a, b)"),
        (r"$m = y \cdot \hat{y}$, step $\Delta t$", "m = y · y\u0302, step Δt"),
        (r"the set $\{x_1, x_2\}$", "the set {x_1, x_2}"),
        (r"$\frac{\partial f}{\partial \mathbf{x}}$", "(∂f)/(∂x)"),
    ],
)
def test_plain_text(fragment, expected):
    assert seo.plain_text(fragment) == expected


def test_shorten_cuts_at_a_word():
    assert seo.shorten("short") == "short"
    cut = seo.shorten("word, " * 40)
    assert cut.endswith("word…") and len(cut) <= 161


def _canonical(html: str) -> str:
    match = re.search(r'<link rel="canonical" href="([^"]*)"', html)
    return match[1] if match else ""


def _noindex(html: str) -> bool:
    return '<meta name="robots" content="noindex">' in html


@pytest.fixture
def built(app, tmp_path):
    out = tmp_path / "dist"
    build(app, out, PREFIX)
    return out


def _read(out, name):
    return (out / name).read_text(encoding="utf-8")


def test_card_page(built):
    html = _read(built, f"card/{CARD}.html")
    assert _canonical(html) == f"{BASE}{PREFIX}/card/{CARD}"
    assert not _noindex(html)
    assert f'content="{BASE}{PREFIX}/assets/share.png' in html
    script = re.search(r'ld\+json">(.*?)</script>', html, re.S)
    assert script
    data = json.loads(script[1])
    assert [i["name"] for i in data["itemListElement"]] == [
        "Cards",
        "Algebra",
        "Quadratic Equation",
    ]
    assert data["itemListElement"][-1]["item"] == f"{BASE}{PREFIX}/card/{CARD}"


def test_topic_page_has_its_own_title_and_introduction(built):
    html = _read(built, "topic/algebra.html")
    intro = "Equations and the rules for rearranging them."
    assert "<title>Algebra flash cards — Demo Flash Cards</title>" in html
    assert f'<meta name="description" content="{intro}">' in html
    assert f'<p class="topic-intro">{intro}</p>' in html
    assert _canonical(html) == f"{BASE}{PREFIX}/topic/algebra"


@pytest.mark.parametrize(
    "page",
    [
        f"path/{CARD}.html",
        "quiz.html",
        "quiz/algebra.html",
        "recent.html",
        "random.html",
        "404.html",
    ],
)
def test_pages_kept_out_of_search_results(built, page):
    html = _read(built, page)
    assert _noindex(html) and not _canonical(html)


def test_sitemap_lists_only_pages_worth_indexing(built):
    urls = re.findall(r"<loc>(.*?)</loc>", _read(built, "sitemap.xml"))
    assert len(urls) == len(set(urls))
    assert f"{BASE}{PREFIX}/card/{CARD}" in urls
    assert f"{BASE}{PREFIX}/topic/algebra" in urls
    assert not [u for u in urls if re.search(r"/(path|quiz|recent|random)\b", u)]
    for url in urls:
        path = url.removeprefix(f"{BASE}{PREFIX}").strip("/")
        page = _read(built, f"{path}.html" if path else "index.html")
        assert not _noindex(page), url


def test_small_tag_pages_are_not_indexed(built):
    pages = {p: p.read_text(encoding="utf-8") for p in (built / "tag").rglob("*.html")}
    assert pages
    for path, html in pages.items():
        tagged = re.search(r"(\d+) cards? tagged", html)
        assert tagged
        assert _noindex(html) == (int(tagged[1]) < seo.MIN_TAG_CARDS), path


def test_one_spelling_of_a_tag_is_indexed(site_dir, tmp_path):
    cards = sorted((site_dir / "cards").rglob("*.md"))[:3]
    for card, tag in zip(cards, ("Shared", "Shared", "shared"), strict=True):
        text = card.read_text()
        card.write_text(re.sub(r"(\*\*Tags:\*\*.*)", rf"\1, {tag}", text))
    out = tmp_path / "dist"
    build(create_app(site_dir), out, PREFIX)
    assert not _noindex(_read(out, "tag/Shared.html"))
    assert _noindex(_read(out, "tag/shared.html"))
    sitemap = _read(out, "sitemap.xml")
    assert "/tag/Shared<" in sitemap and "/tag/shared<" not in sitemap


def test_without_a_base_url_nothing_needs_an_address(site_dir):
    toml = site_dir / "site.toml"
    toml.write_text(toml.read_text().replace(f'base_url = "{BASE}"\n', ""))
    client = create_app(site_dir).test_client()
    html = client.get(f"/card/{CARD}").get_data(as_text=True)
    assert not _canonical(html)
    assert "ld+json" not in html and "og:image" not in html
    assert client.get("/sitemap.xml").status_code == 404


@pytest.mark.parametrize(
    "setting",
    [
        'base_url = "https://example.com/"',
        'base_url = "example.com"',
        'share_image = "missing.png"',
    ],
)
def test_wrong_settings_are_refused(site_dir, setting):
    key = setting.split()[0]
    toml = site_dir / "site.toml"
    toml.write_text(re.sub(rf"^{key} = .*$", setting, toml.read_text(), flags=re.M))
    with pytest.raises(ValueError, match=key):
        load_site(site_dir)


def test_introduction_for_an_unknown_topic_is_refused(site_dir):
    toml = site_dir / "site.toml"
    toml.write_text(toml.read_text() + '"Astrology" = "Stars."\n')
    with pytest.raises(ValueError, match="Astrology"):
        load_site(site_dir)
