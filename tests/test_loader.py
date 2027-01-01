"""Card parsing, maths protection and loading."""

import pytest

from flash_cards import create_app
from flash_cards.loader import _parse_card, _protect_math


def test_protect_math_basic():
    """Backslashes in maths are doubled so markdown-it leaves one behind."""
    text = r"Let $x = \frac{1}{2}$ and $y = \sigma^2$."
    assert _protect_math(text) == r"Let $x = \\frac{1}{2}$ and $y = \\sigma^2$."


def test_protect_math_display():
    assert _protect_math("Maths:\n$$\n\\mu = 0\n$$") == "Maths:\n$$\n\\\\mu = 0\n$$"


def test_card_html_is_escaped(client):
    from flash_cards import loader

    assert "<script>" not in loader._md.render("<script>alert(1)</script>")


def test_parse_card(site):
    card = _parse_card(site.cards_dir / "algebra/quadratic-equation.md", site)
    assert card["id"] == "algebra/quadratic-equation"
    assert card["name"] == "Quadratic Equation"
    assert card["topic"] == "Algebra"
    assert card["tags"] == "equations,roots,parabola"


@pytest.mark.parametrize(
    ("field", "message"),
    [("**Topic:**", r"Missing '\*\*Topic:\*\*'"), ("**Tags:**", r"Missing '\*\*Tags")],
)
def test_parse_card_missing_field(site, field, message):
    path = site.cards_dir / "algebra/function.md"
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text(
        "\n".join(line for line in lines if not line.startswith(field)),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match=message):
        _parse_card(path, site)


def test_unknown_topic_stops_startup(site_dir):
    path = site_dir / "cards/algebra/function.md"
    path.write_text(
        path.read_text(encoding="utf-8").replace("Algebra", "Alchemy"), encoding="utf-8"
    )
    with pytest.raises(ValueError, match=r"Unknown topic 'Alchemy'.*site\.toml"):
        create_app(site_dir)


def test_removing_a_topic_invalidates_the_cached_cards(site_dir):
    create_app(site_dir)
    toml = site_dir / "site.toml"
    toml.write_text(
        toml.read_text(encoding="utf-8").replace('"Logic & Proof"', '"Logic"'),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Unknown topic"):
        create_app(site_dir)


def test_deleted_cards_leave_the_database(site_dir):
    create_app(site_dir)
    (site_dir / "cards/algebra/function.md").unlink()
    client = create_app(site_dir).test_client()
    assert client.get("/card/algebra/linear-equation").status_code == 200
    ids = [c["id"] for c in client.get("/search-data.json").get_json()]
    assert "algebra/function" not in ids
