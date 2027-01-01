"""The static build (``flash_cards/static_site.py``) and the path routes it uses."""

import json
from pathlib import PurePosixPath

import pytest

from flash_cards.config import topic_slug
from flash_cards.static_site import (
    MARKER,
    BuildError,
    build,
    find_missing_links,
    page_urls,
    url_to_file,
)

PREFIX = "/cards/demo"
CARD = "algebra/quadratic-equation"


@pytest.fixture
def built(app, tmp_path):
    """The whole demo site, which also fails on any link that no file serves."""
    out = tmp_path / "dist"
    result = build(app, out, PREFIX)
    return out, result


def test_topic_slug_round_trips(site):
    assert topic_slug("Logic & Proof") == "logic-proof"
    assert len(site.topic_by_slug) == len(site.topics)
    assert site.topic_by_slug["logic-proof"] == "Logic & Proof"


@pytest.mark.parametrize(
    "url, expected",
    [
        ("/", "index.html"),
        ("/graph", "graph.html"),
        ("/search-data.json", "search-data.json"),
        (f"/card/{CARD}", f"card/{CARD}.html"),
        ("/tag/P%26L%20attribution", "tag/P&L attribution.html"),
        ("/tag/30/360", "tag/30/360.html"),
    ],
)
def test_url_to_file(url, expected):
    assert url_to_file(url) == PurePosixPath(expected)


@pytest.mark.parametrize("url", ["/tag/..", "/tag/a//b", "/tag/%00x"])
def test_url_to_file_rejects_unsafe_names(url):
    with pytest.raises(BuildError):
        url_to_file(url)


def test_page_urls_cover_every_card_tag_and_topic(app):
    urls = page_urls(app)
    assert len(urls) == len(set(urls))
    for expected in (
        f"/card/{CARD}",
        f"/path/{CARD}",
        "/tag/d/dx",
        "/topic/logic-proof",
        "/quiz/algebra",
        "/",
        "/graph",
        "/formulas",
        "/recent",
        "/quiz",
        "/random",
    ):
        assert expected in urls


def test_build_writes_prefixed_pages(built):
    out, result = built
    assert result.pages > 7
    assert (out / MARKER).is_file()
    index = (out / "index.html").read_text(encoding="utf-8")
    assert f'href="{PREFIX}/card/' in index
    assert f'href="{PREFIX}/static/style.css?v=' in index
    card = (out / f"card/{CARD}.html").read_text(encoding="utf-8")
    assert f'href="{PREFIX}/topic/' in card  # breadcrumb uses the path route
    assert (out / "tag/d/dx.html").is_file()
    assert (out / "static/style.css").is_file()
    assert json.loads((out / "recent.json").read_text(encoding="utf-8"))
    assert json.loads((out / "search-data.json").read_text(encoding="utf-8"))


def test_pages_take_everything_specific_from_the_site(built):
    out, _ = built
    card = (out / f"card/{CARD}.html").read_text(encoding="utf-8")
    assert "Quadratic Equation: formula and explanation — Demo Cards" in card
    assert "'demo:visited_cards'" in card
    assert 'const FC_STORAGE_PREFIX = "demo:";' in card
    quiz = (out / "quiz/algebra.html").read_text(encoding="utf-8")
    assert "'demo:quiz_known'" in quiz
    for page in out.rglob("*.html"):
        assert "Quant" not in page.read_text(encoding="utf-8"), page


def test_build_writes_browser_stand_ins(built):
    out, _ = built
    assert "goRandom" in (out / "random.html").read_text(encoding="utf-8")
    assert "theme=barbie" in (out / "barbie.html").read_text(encoding="utf-8")
    not_found = (out / "404.html").read_text(encoding="utf-8")
    assert "slug-matches" in not_found and "Card not found" in not_found
    # Old ?tag= / ?topic= links are forwarded to the path pages.
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "URLSearchParams" in index and f"{PREFIX}/topic/calculus" in index
    quiz = (out / "quiz.html").read_text(encoding="utf-8")
    assert f"{PREFIX}/quiz/algebra" in quiz
    assert "data-date=" in (out / "recent.html").read_text(encoding="utf-8")


def test_build_writes_no_compressed_copies(built):
    """Caddy compresses on the fly; its precompressed option answers 206."""
    out, _ = built
    assert not list(out.rglob("*.gz")) and not list(out.rglob("*.zst"))


def test_build_leaves_the_live_app_unchanged(app, built, client):
    """The static stand-ins and their cached pages must not leak into the app."""
    assert not app.config["STATIC_BUILD"]
    assert client.get("/random").status_code == 302
    assert "URLSearchParams" not in client.get("/").data.decode()


def test_missing_links_are_reported(built):
    out, _ = built
    (out / "graph.html").unlink()
    missing = find_missing_links(out, PREFIX)
    assert missing == [f"{PREFIX}/graph"]


def test_build_fails_on_a_non_200_page(app, tmp_path):
    with pytest.raises(BuildError, match="404"):
        build(app, tmp_path / "dist", PREFIX, urls=["/card/no/such-card-anywhere"])


def test_build_refuses_a_foreign_directory(app, tmp_path):
    (tmp_path / "keep.txt").write_text("not a build")
    with pytest.raises(BuildError, match="not a previous build"):
        build(app, tmp_path, PREFIX, urls=["/"])
    assert (tmp_path / "keep.txt").exists()


def test_topic_and_quiz_path_routes(client):
    page = client.get("/topic/calculus")
    assert page.status_code == 200
    assert 'id="topic-1" open' in page.data.decode()
    assert client.get("/topic/not-a-topic").status_code == 404
    assert client.get("/quiz/algebra").status_code == 200
    assert client.get("/quiz/not-a-topic").status_code == 404
    assert 'href="/quiz/algebra"' in client.get("/quiz").data.decode()


def test_tag_with_a_slash_has_a_page(client):
    assert client.get("/tag/d/dx").status_code == 200
