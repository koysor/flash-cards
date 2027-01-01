"""Fixtures: each test gets its own copy of the demo site."""

import os
import shutil
from pathlib import Path

import pytest

from flash_cards import create_app
from flash_cards.config import load_site

DEMO = Path(__file__).parent / "fixtures" / "demo-site"

# create_app() refuses to start without SECRET_KEY unless FLASK_DEBUG is on.
os.environ.setdefault("SECRET_KEY", "test-secret-key")


@pytest.fixture
def site_dir(tmp_path):
    """A writable copy of the demo site, so tests never change the committed one."""
    root = tmp_path / "site"
    shutil.copytree(DEMO, root, ignore=shutil.ignore_patterns("graph.db*", "dist"))
    return root


@pytest.fixture
def site(site_dir):
    return load_site(site_dir)


@pytest.fixture
def app(site):
    app = create_app(site)
    app.config.update({"TESTING": True})
    return app


@pytest.fixture
def client(app):
    return app.test_client()
