# flash-cards

Engine for static flash card sites. Cards are Markdown files with KaTeX maths,
links between them form a knowledge graph, and each site is rendered to static
files with search, tags, study paths, a formula sheet and a self-test quiz.

The engine holds no content. A *site folder* supplies the cards and settings,
and can live in any repository.

## Use it from a site repository

In `pyproject.toml`, pin a release:

```toml
dependencies = ["flash-cards"]

[tool.uv.sources]
flash-cards = { git = "https://github.com/koysor/flash-cards", tag = "v1.0.0" }
```

Then run `uv sync`. Upgrading means changing the tag.

To try unreleased engine changes against a site, from the site repository:

```bash
uv run --with-editable ../flash-cards flash-cards serve .
```

## Commands

Each takes a site folder, which defaults to the current directory.

| Command | What it does |
|---|---|
| `flash-cards serve [SITE]` | Local server at http://127.0.0.1:5000 (`--port`, `--debug`) |
| `flash-cards build [SITE]` | Static site in `SITE/dist` (`--out`, `--prefix`); fails on a broken internal link. Needs Linux |
| `flash-cards check [SITE] [PATH ...]` | Authoring rules for cards and edges; exit 1 on an error |
| `flash-cards check-urls [SITE]` | Links in `resources.json` (`--force`, `--card ID`, `--changed`) |
| `flash-cards update-stats [SITE]` | Card and topic counts in the site's `README.md` |
| `flash-cards install-hooks [SITE ...]` | Git pre-commit hook that runs the last two |

## Site folder

```text
site.toml         settings (below)
cards/<topic>/    one Markdown file per card
edges.json        [{"source": id, "target": id, "label": ..., "description": ...}]
resources.json    {card id: {"websites": [{"title", "url"}], "videos": [...]}}
notation.json     {LaTeX command: {"symbol", "meaning"}}
key-terms.json    {variable name: {"symbol", "meaning"}}
graph.db          cache, written at startup (ignore it in git)
```

A card's ID is its path under `cards/` without `.md`, such as `algebra/function`.

### site.toml

[tests/fixtures/demo-site/site.toml](tests/fixtures/demo-site/site.toml) shows
every setting.

| Setting | Meaning |
|---|---|
| `id` | Permanent short name, such as `maths-gcse` |
| `name`, `short_name` | Site title, and the short form used in page titles |
| `description` | Description of the site, for search engines and link previews |
| `card_description` | Description of a card that has no summary section |
| `url_prefix` | Path the static site is served under (optional) |
| `storage_prefix` | Prefix of the browser storage keys for a reader's progress (default `"<id>:"`) |
| `repository` | Site source, named to the servers the link check visits (optional) |
| `unchecked_domains` | Hosts whose links are not checked (optional) |
| `[sections] required` | `##` headings every card has, in order |
| `[sections] summary`, `formula` | Headings used by the quiz and the formula sheet |
| `[topics]` | Topic name = colour |

### Card format

```markdown
# Concept Name

**Topic:** <a topic in site.toml>
**Tags:** tag1, tag2, tag3
**Created:** YYYY-MM-DD
**Author:** <name>

---

## Definition
```

The sections that follow are those in `site.toml`. `Created` is optional and
falls back to the file's modification time. Use `$...$` and `$$...$$` for maths.

## Development

```bash
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run ty check
uv run flash-cards serve tests/fixtures/demo-site --debug
```

CI also checks and builds the
[quant finance flash cards](https://github.com/koysor/quant-finance-flash-cards)
with each change.
