# CLAUDE.md

Guidance for Claude Code in this repository: the engine behind several static
flash card sites. `README.md` covers the commands and the site folder format.

**This repository is public.** Never name or describe a private repository in
anything committed here.

## The one rule

**The engine never checks which site it is running.** No site name, topic,
section heading, domain or URL of a particular site belongs in `src/`. A
difference between sites is a setting in `site.toml`, read in
`src/flash_cards/config.py` into a `Site` and documented in `README.md`.

## Commands

```bash
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run ty check
uv run flash-cards serve tests/fixtures/demo-site --debug
```

## Architecture

Flask app over a SQLite cache of Markdown cards and their edges; production
sites are the static render of that app.

| Module in `src/flash_cards/` | Role |
|---|---|
| `config.py` | Reads and validates `site.toml`; the site's file locations |
| `__init__.py` | `create_app(site_folder)`: load cards and edges, register routes |
| `loader.py` | Parses cards (regex metadata, markdown-it body, protected maths) |
| `assets.py` | Diagrams in a site's `assets/`: card links to them, and their addresses |
| `quiz.py` | The quiz's question or blanked summary, and closed answers on card pages |
| `seo.py` | Descriptions, titles, breadcrumbs and the sitemap's pages |
| `db.py` | All SQL; `configure()` points it at a site |
| `routes.py` | All pages |
| `static_site.py` | Requests every page through the test client and writes files |
| `checks.py`, `links.py`, `stats.py`, `hooks.py` | Behind the `check`, `check-urls`, `update-stats` and `install-hooks` commands |
| `cli.py` | The `flash-cards` command |

- **One site per process:** the database paths and cached header counts are
  module globals, set by the latest `create_app()`.
- **`graph.db` is derived.** It is rebuilt when a card changes, and entirely
  when the engine's Python files, the sidebar JSON or the topic list change.
- **Templates are dedented** at compile time: never put `<pre>` or `<textarea>`
  directly in a template, and do not turn on `trim_blocks`.
- **Images in card HTML** are stored as `asset:<name>`. A route that puts card
  HTML on a page passes it through `with_asset_urls()`.
- **Static build:** query strings cannot select a file, so link to path routes
  (`/topic/<slug>`). Every new page must be reachable from `page_urls()` and
  built with `url_for`, so that a URL prefix works.
- **`static/base.js`** is shared by all pages and may be newer than a cached
  page, so read page-provided values defensively (`fcUrl()`, `VISITED_KEY`).
- Request database connections are read-only unless `ALLOW_EDGE_EDIT=1`.

Outside `src/`, `.github/workflows/deploy-site.yml` is the reusable workflow that
sites deploy with. CI runs its build job on the demo site; its publish job only
runs when a site calls it.

## Tests

Tests use `tests/fixtures/demo-site/`, copied afresh for each test. Do not make
them depend on a real site's content.

## Releasing

Sites pin a tag, both as a dependency and to call
`.github/workflows/deploy-site.yml`. Bump `version` in `pyproject.toml`, run
`uv lock`, merge to `main`, wait for CI (which builds a real site), then tag
`vX.Y.Z` and push the tag. Changing a `site.toml` setting, a command, or an
input or secret of `deploy-site.yml` in a way sites must react to is a new
major version.
