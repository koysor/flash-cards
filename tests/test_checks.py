"""The authoring rules applied by ``flash-cards check``."""

import json

import pytest

from flash_cards.checks import check_card, check_edges, run

VALID = """# Name

**Topic:** Algebra
**Tags:** one, two, three
**Author:** Unknown

---

## Definition

Text.

## Key Formula

$$x$$

## Example

Text.

## Remember

Text.
"""


def test_the_demo_site_passes(site):
    assert run(site, []) == 0


def test_valid_card_has_no_findings(site):
    assert check_card(VALID, site) == ([], [])


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("Algebra", "Alchemy", "unknown topic"),
        ("**Author:** Unknown\n", "", "no **Author:**"),
        ("## Example", "## Worked", "'## Example'"),
        ("Text.", "The color.", "American spelling 'color'"),
        ("Text.", "| $|x|$ |", "bare '|'"),
        ("Text.", r"Here \(x\).", "not \\(...\\)"),
    ],
)
def test_broken_card_is_reported(site, old, new, expected):
    errors, _ = check_card(VALID.replace(old, new, 1), site)
    assert any(expected in error for error in errors), errors


def test_plural_formula_heading_counts(site):
    text = VALID.replace("## Key Formula", "## Key Formulae (two)")
    assert check_card(text, site) == ([], [])


def test_style_limits_only_warn(site):
    text = VALID.replace("one, two, three", "one").replace("Text.", "word " * 151, 1)
    errors, warnings = check_card(text, site)
    assert not errors
    assert len(warnings) == 2


def test_bad_edges_fail_the_check(site):
    edge = {"source": "algebra/function", "target": "algebra/missing"}
    site.edges_path.write_text(json.dumps([edge, edge]), encoding="utf-8")
    errors = check_edges(site)
    assert "unknown card 'algebra/missing'" in errors
    assert "repeated edge algebra/function -> algebra/missing" in errors
    assert run(site, []) == 1


def test_checking_one_folder_leaves_the_edges_alone(site):
    site.edges_path.write_text('[{"source": "a", "target": "b"}]', encoding="utf-8")
    assert run(site, [site.cards_dir / "algebra"]) == 0
    assert run(site, [site.cards_dir / "nothing-here"]) == 2
