"""Diagrams in ``assets/``: checked, served, linked from pages and copied."""

import pytest

from flash_cards import create_app
from flash_cards.checks import check_card, run
from flash_cards.static_site import BuildError, build

PREFIX = "/cards/demo"
CARD = "algebra/linear-equation"
SRC = "../../assets/algebra/line.svg"
IMAGE = f"![A straight line with a positive gradient]({SRC})"


def card_path(site_dir):
    return site_dir / "cards" / f"{CARD}.md"


def edit_card(site_dir, old, new):
    path = card_path(site_dir)
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


@pytest.mark.parametrize("page", [f"/card/{CARD}", "/formulas", "/quiz/algebra"])
def test_pages_showing_card_text_link_the_image(site_dir, page):
    # The formula sheet and quiz show only some sections, so put it in those.
    edit_card(site_dir, "$$y = mx + c$$", f"$$y = mx + c$$\n\n{IMAGE}")
    client = create_app(site_dir).test_client()

    text = client.get(page, headers={"X-Forwarded-Prefix": PREFIX}).get_data(
        as_text=True
    )

    assert "asset:" not in text
    # The quiz holds its HTML in JSON, which escapes the quotes.
    assert f"{PREFIX}/assets/algebra/line.svg?v=" in text


def test_the_image_is_served(client):
    response = client.get("/assets/algebra/line.svg")

    assert response.status_code == 200
    assert response.mimetype == "image/svg+xml"


@pytest.mark.parametrize("url", ["/assets/../site.toml", "/assets/%2e%2e/site.toml"])
def test_only_the_assets_folder_is_served(client, url):
    assert client.get(url).status_code == 404


def test_build_copies_the_images(app, tmp_path):
    out = tmp_path / "dist"

    build(app, out, PREFIX)

    assert (out / "assets" / "algebra" / "line.svg").is_file()
    page = (out / "card" / f"{CARD}.html").read_text(encoding="utf-8")
    assert f'src="{PREFIX}/assets/algebra/line.svg?v=' in page


def test_build_fails_on_a_missing_image(site_dir, tmp_path):
    (site_dir / "assets" / "algebra" / "line.svg").unlink()

    with pytest.raises(BuildError, match="algebra/line.svg"):
        build(create_app(site_dir), tmp_path / "dist", PREFIX)


def test_an_image_outside_assets_stops_the_app(site_dir):
    edit_card(site_dir, SRC, "line.svg")

    with pytest.raises(ValueError, match="not in the site's assets/ folder"):
        create_app(site_dir)


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("../../assets/algebra/missing.svg", "does not exist"),
        ("line.svg", "not a file in the site's assets/ folder"),
        ("../../assets/../site.toml", "not a file in the site's assets/ folder"),
        ("/assets/algebra/line.svg", "not a file in the site's assets/ folder"),
        ("https://example.com/line.svg", "not a file in the site's assets/ folder"),
        ("../../assets/algebra/line.txt", "is not one of"),
    ],
)
def test_a_broken_image_fails_the_check(site_dir, site, src, expected):
    text = card_path(site_dir).read_text(encoding="utf-8").replace(SRC, src)

    errors, _ = check_card(text, site, card_path(site_dir))

    assert any(expected in error for error in errors), errors


def test_an_image_without_a_description_only_warns(site_dir, site):
    text = card_path(site_dir).read_text(encoding="utf-8")

    errors, warnings = check_card(
        text.replace(IMAGE, f"![]({SRC})"), site, card_path(site_dir)
    )

    assert not errors
    assert any("no description" in warning for warning in warnings)


def test_an_image_in_code_is_not_checked(site_dir, site):
    text = card_path(site_dir).read_text(encoding="utf-8")

    assert check_card(
        text.replace(IMAGE, "`![x](missing.svg)`"), site, card_path(site_dir)
    ) == ([], [])


def test_the_check_finds_images_from_a_relative_path(site_dir, site, monkeypatch):
    monkeypatch.chdir(site_dir)

    assert run(site, [card_path(site_dir).relative_to(site_dir)]) == 0
