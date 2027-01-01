"""The quiz's questions and blanked summaries, and closed answers on card pages."""

import json
import re

import pytest

from flash_cards import create_app
from flash_cards.checks import check_card
from flash_cards.quiz import BLANK, blank_name

from test_checks import VALID


def quiz_items(client, slug="algebra"):
    page = client.get(f"/quiz/{slug}").data.decode()
    items = re.search(r"const ITEMS = (.*);\n", page)
    assert items
    return {item["name"]: item for item in json.loads(items[1])}


def test_a_card_with_a_question_is_asked_it(client):
    item = quiz_items(client)["Quadratic Equation"]
    assert "5x + 6 = 0" in item["question"]
    assert "x = 3" in item["answer"]
    assert "definition" not in item


def test_other_cards_are_asked_for_their_name(client):
    item = quiz_items(client)["Linear Equation"]
    assert "question" not in item
    assert "straight line" in item["prompt"]
    assert "straight line" in item["definition"]


def test_card_page_keeps_the_answer_closed(client):
    page = client.get("/card/algebra/quadratic-equation").data.decode()
    details = re.search(r'<details class="card-answer">(.*?)</details>', page, re.S)
    assert details and "x = 3" in details[1]
    assert "5x + 6 = 0" not in details[1]


def test_a_question_can_show_a_diagram(site_dir):
    card = site_dir / "cards/algebra/quadratic-equation.md"
    image = "![A straight line](../../assets/algebra/line.svg)"
    card.write_text(
        card.read_text().replace("## Question\n", f"## Question\n\n{image}\n")
    )
    item = quiz_items(create_app(site_dir).test_client())["Quadratic Equation"]
    assert "/assets/algebra/line.svg?v=" in item["question"]


def test_headings_can_be_renamed(site_dir):
    config = site_dir / "site.toml"
    config.write_text(
        config.read_text().replace(
            "[sections]", '[sections]\nquestion = "Try It"\nanswer = "Solution"'
        )
    )
    card = site_dir / "cards/algebra/quadratic-equation.md"
    card.write_text(
        card.read_text()
        .replace("## Question", "## Try It")
        .replace("## Answer", "## Solution")
    )
    client = create_app(site_dir).test_client()
    assert "x = 3" in quiz_items(client)["Quadratic Equation"]["answer"]


@pytest.mark.parametrize(
    ("html", "name", "expected"),
    [
        ("A decision tree splits data.", "Decision Trees", f"A {BLANK} splits data."),
        ("Draw decision-trees.", "Decision Tree", f"Draw {BLANK}."),
        ("The VaR of a book.", "Value at Risk (VaR)", f"The {BLANK} of a book."),
        # A bold term that shares a word with the name gives it away too.
        (
            "<p><strong>Estimating beta</strong> uses returns.</p>",
            "Beta Estimation",
            f"<p><strong>{BLANK}</strong> uses returns.</p>",
        ),
        # Other bold words stay.
        (
            "<p>Share the <strong>denominator</strong>.</p>",
            "Adding Fractions",
            "<p>Share the <strong>denominator</strong>.</p>",
        ),
        # Maths commands and tag attributes are left alone.
        (r"$\beta$ is beta.", "Beta", rf"$\beta$ is {BLANK}."),
        (r"$\text{VaR}_{99}$", "VaR", r"$\text{?}_{99}$"),
        (r"$\begin{matrix}a\end{matrix}$", "Matrix", r"$\begin{matrix}a\end{matrix}$"),
        # A bracketed qualifier is not another name for the card.
        ("A Greek letter.", "Delta (Greeks)", "A Greek letter."),
        # Nor need the summary repeat the whole name to give it away.
        (
            "Vasicek parameter estimation fits a model.",
            "Vasicek Parameter Estimation via MLE",
            f"{BLANK} fits a model.",
        ),
        (
            "<p>Detoning removes noise.</p>",
            "Detoning Covariance Matrices",
            f"<p>{BLANK} removes noise.</p>",
        ),
        ('<a href="/vega">Vega</a>', "Vega", f'<a href="/vega">{BLANK}</a>'),
    ],
)
def test_blank_name(html, name, expected):
    assert blank_name(html, name) == expected


@pytest.mark.parametrize("heading", ["Question", "Answer"])
def test_question_and_answer_go_together(site, heading):
    errors, _ = check_card(VALID + f"\n## {heading}\n\nText.\n", site)
    assert errors == ["'## Question' and '## Answer' must be used together"]
