"""The link checker (no network is used)."""

import asyncio
import json
import subprocess
from typing import Any

import pytest

from flash_cards import links


@pytest.fixture
def checked(site, monkeypatch):
    """Two cards' resources, and the list of URLs the checker requests."""
    resources = {
        name: {"websites": [{"title": name, "url": f"https://example.com/{name}"}]}
        for name in ("risk/a", "risk/b")
    }
    site.resources_path.write_text(json.dumps(resources), encoding="utf-8")
    urls = []

    async def check_url(session, semaphore, card_id, category, entry, unchecked=()):
        urls.append(entry["url"])
        return card_id, category, entry["title"], entry["url"], True

    monkeypatch.setattr(links, "check_url", check_url)
    return urls


def test_card_checks_only_that_card(site, checked):
    assert links.run(site, card="risk/b") == 0
    assert checked == ["https://example.com/risk/b"]


def test_force_checks_every_card(site, checked):
    assert links.run(site, force=True) == 0
    assert len(checked) == 2


def test_unknown_card_fails(site, checked):
    assert links.run(site, card="risk/missing") == 1
    assert checked == []


def test_changed_checks_only_staged_changes(site, checked):
    path = site.resources_path

    def git(*arguments):
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run(
            ["git", *identity, *arguments],
            cwd=path.parent,
            check=True,
            capture_output=True,
        )

    # The site sits in a subfolder of its repository, as in a multi-site repo.
    git("init", "..")
    git("add", path.name)
    git("commit", "--no-verify", "-m", "first")
    resources = json.loads(path.read_text(encoding="utf-8"))
    resources["risk/c"] = {"websites": [{"title": "c", "url": "https://c.test"}]}
    path.write_text(json.dumps(resources), encoding="utf-8")
    git("add", path.name)
    # An unstaged edit is not part of the commit, so it is not checked.
    resources["risk/a"] = {"websites": [{"title": "a", "url": "https://a.test"}]}
    path.write_text(json.dumps(resources), encoding="utf-8")

    assert links.run(site, changed=True) == 0
    assert checked == ["https://c.test"]


class FakeSession:
    """Answers every request with one status and records what was asked."""

    def __init__(self, status):
        self.status, self.headers, self.requests = status, {}, []

    def get(self, url, **options):
        self.requests.append((url, options.get("params")))
        return self

    head = get

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


def check(url, status):
    session: Any = FakeSession(status)
    result = asyncio.run(
        links.check_url(
            session,
            asyncio.Semaphore(1),
            "risk/a",
            "videos",
            {"title": "t", "url": url},
        )
    )
    return result[4], session.requests


@pytest.mark.parametrize(
    ("status", "ok"), [(200, True), (401, True), (400, False), (404, False)]
)
def test_youtube_video_is_looked_up(status, ok):
    url = "https://www.youtube.com/watch?v=abc"
    assert check(url, status) == (
        ok,
        [(links.YOUTUBE_OEMBED, {"url": url, "format": "json"})],
    )


def test_other_pages_are_requested_directly():
    url = "https://example.com/page"
    assert check(url, 401) == (False, [(url, None)])


def test_unchecked_domains_are_not_requested():
    session: Any = FakeSession(404)
    result = asyncio.run(
        links.check_url(
            session,
            asyncio.Semaphore(1),
            "risk/a",
            "websites",
            {"title": "t", "url": "https://www.blocks-robots.example/page"},
            ("blocks-robots.example",),
        )
    )
    assert result[4] and session.requests == []
