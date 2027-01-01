"""Route-level tests: pages, filtering, redirects, study paths and edge removal."""

import json
import re

import pytest

import flash_cards.db as db
from flash_cards.routes import _PATH_MAX, _study_path

CARD = "/card/algebra/quadratic-equation"


def _csrf(client) -> str:
    client.get("/")
    with client.session_transaction() as sess:
        return sess.get("csrf_token", "")


def _first_edge(app):
    with app.app_context():
        row = (
            db.get_db()
            .execute("SELECT id, source_id, target_id FROM edges ORDER BY id LIMIT 1")
            .fetchone()
        )
        return dict(row)


@pytest.fixture
def edit_enabled(monkeypatch):
    monkeypatch.setenv("ALLOW_EDGE_EDIT", "1")


def test_card_detail_ok(client):
    html = client.get(CARD).get_data(as_text=True)
    assert "Quadratic Equation: formula and explanation — Demo Cards" in html
    assert "An equation in which the highest power" in html
    assert "the input" in html  # key term in the sidebar


def test_unknown_card_404(client):
    assert client.get("/card/no-such-topic/no-such-card").status_code == 404


def test_slug_redirect_unique(client):
    resp = client.get("/card/wrong-topic/quadratic-equation")
    assert resp.status_code == 301
    assert resp.headers["Location"].endswith(CARD)


def test_slug_disambiguation(client):
    assert client.get("/card/wrong-topic/function").status_code == 300


def test_search_data(client):
    resp = client.get("/search-data.json")
    assert resp.mimetype == "application/json"
    cards = resp.get_json()
    assert {"id", "name", "topic", "tags", "url", "colour", "blurb"} <= set(cards[0])
    assert b'searchData: "/search-data.json"' in client.get("/").data


def test_index_filtering_by_tag(client):
    page = client.get("/?tag=parabola").data
    assert b'class="card-tile-name">Quadratic Equation</span>' in page
    assert b'class="card-tile-name">Derivative</span>' not in page


def test_index_filtering_by_topic(client):
    page = client.get("/?topic=Calculus").data
    assert b'class="card-tile-name">Derivative</span>' in page
    assert b'class="card-tile-name">Quadratic Equation</span>' not in page


def test_index_collapses_topics_unless_filtered(client):
    full = client.get("/").data.decode()
    assert '<details class="topic-section"' in full
    assert 'topic-section" id="topic-1" open' not in full
    assert 'id="topic-1" open' in client.get("/?topic=Calculus").data.decode()


def test_index_tile_fade_in_delay_is_capped(client):
    """The stagger restarts in each topic and stops after a dozen tiles."""
    page = client.get("/").data.decode()
    delays = [int(d) for d in re.findall(r"--delay:(\d+)ms", page)]
    assert delays and max(delays) <= 12 * 35
    assert delays.count(0) > 1  # one per topic


def test_formulas_are_grouped_by_topic(client):
    page = client.get("/formulas").data
    assert b"All Key Formula sections, grouped by topic" in page
    assert b"y = mx + c" in page
    assert b"Algebra" in page and b"Calculus" in page


def test_quiz_lists_topics_and_serves_a_topic(client):
    assert client.get("/quiz").status_code == 200
    assert client.get("/quiz?topic=Algebra").status_code == 200
    assert client.get("/quiz?topic=Nope").status_code == 404


def test_graph_legend_lists_only_topics_with_cards(client):
    page = client.get("/graph").data
    assert b"Calculus" in page
    assert b"Geometry" not in page


def test_recent_json_is_newest_first(client):
    dates = [c["created_date"] for c in client.get("/recent?format=json").get_json()]
    assert dates == sorted(dates, reverse=True) and len(dates) == 7


def test_recent_filters_by_date(client):
    resp = client.get("/recent?format=json&start=2026-02-01&end=2026-02-28")
    assert {c["id"] for c in resp.get_json()} == {
        "calculus/derivative",
        "calculus/limit",
        "calculus/function",
    }


def test_recent_rejects_invalid_dates(client):
    assert client.get("/recent?start=not-a-date&end=xyz").status_code == 400


def test_study_path_is_bounded_and_ends_at_card(app, client):
    with app.app_context():
        for card in db.get_all_cards():
            steps, _ = _study_path(card["id"])
            assert steps[-1]["id"] == card["id"]
            assert len(steps) <= _PATH_MAX
            assert len({s["id"] for s in steps}) == len(steps)
        steps, _ = _study_path("calculus/derivative")
    # Direct prerequisites sit immediately before the card.
    assert steps[-2]["id"] in {"calculus/limit", "algebra/quadratic-equation"}
    assert client.get("/path/calculus/derivative").status_code == 200


def test_study_path_unknown_card_404(client):
    assert client.get("/path/no-such/card").status_code == 404


def test_remove_link_disabled_by_default(client, app, monkeypatch):
    monkeypatch.delenv("ALLOW_EDGE_EDIT", raising=False)
    edge = _first_edge(app)
    resp = client.post(
        f"/card/{edge['source_id']}/remove-link",
        data={"csrf_token": _csrf(client), "edge_id": str(edge["id"])},
    )
    assert resp.status_code == 404


def test_remove_link_requires_csrf(client, app, edit_enabled):
    edge = _first_edge(app)
    resp = client.post(
        f"/card/{edge['source_id']}/remove-link",
        data={"csrf_token": "bogus", "edge_id": str(edge["id"])},
    )
    assert resp.status_code == 403


def test_remove_link_deletes_edge_and_updates_file(client, app, site, edit_enabled):
    edge = _first_edge(app)
    resp = client.post(
        f"/card/{edge['source_id']}/remove-link",
        data={"csrf_token": _csrf(client), "edge_id": str(edge["id"])},
    )
    assert resp.status_code == 302
    saved = json.loads(site.edges_path.read_text(encoding="utf-8"))
    assert not any(
        e["source"] == edge["source_id"] and e["target"] == edge["target_id"]
        for e in saved
    )


def test_remove_link_bad_edge_id(client, app, edit_enabled):
    edge = _first_edge(app)
    resp = client.post(
        f"/card/{edge['source_id']}/remove-link",
        data={"csrf_token": _csrf(client), "edge_id": "abc"},
    )
    assert resp.status_code == 400
