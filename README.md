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
flash-cards = { git = "https://github.com/koysor/flash-cards", tag = "v1.4.0" }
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
| `flash-cards check [SITE] [PATH ...]` | Authoring rules for cards, their images and edges; exit 1 on an error |
| `flash-cards check-urls [SITE]` | Links in `resources.json` (`--force`, `--card ID`, `--changed`) |
| `flash-cards update-stats [SITE]` | Card and topic counts in the site's `README.md` |
| `flash-cards install-hooks [SITE ...]` | Git pre-commit hook that runs the last two |

Two environment variables change how `serve` behaves: `PORT` sets the port, and
`ALLOW_EDGE_EDIT=1` adds a button on card pages that removes a link from
`edges.json`. `build` refuses to run with the second set.

`update-stats` rewrites a line of the site's `README.md` that reads
`N cards · N topics · N concept connections`, and the counts in any table rows
of the form `| Topic name | N | … |`. Start a new README with the line in place,
with any numbers.

## Site folder

```text
site.toml         settings (below)
cards/<topic>/    one Markdown file per card
assets/           diagrams the cards show (optional)
edges.json        [{"source": id, "target": id, "label": ..., "description": ...}]
resources.json    {card id: {"websites": [{"title", "url"}], "videos": [...]}}
AUTHORING.md      how to write this site's cards (optional; see below)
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
| `base_url` | Address the site is published at, such as `https://example.org`, with no path (optional; see [Search engines](#search-engines)) |
| `share_image` | Image in `assets/` shown when a page is shared, ideally a 1200×630 PNG (optional) |
| `storage_prefix` | Prefix of the browser storage keys for a reader's progress (default `"<id>:"`) |
| `repository` | Site source, named to the servers the link check visits (optional) |
| `unchecked_domains` | Hosts whose links are not checked (optional) |
| `[sections] required` | `##` headings every card has, in order |
| `[sections] summary`, `formula` | Headings used by the quiz and the formula sheet |
| `[sections] question`, `answer` | Optional. Headings the quiz asks and reveals; `Question` and `Answer` by default |
| `[topics]` | Topic name = colour |
| `[topic_intros]` | Optional. Topic name = a few sentences shown at the top of that topic's page |

### Search engines

Every card page has a title saying what is on it and a description taken from its
summary section, with maths written as text. Each topic page has its own title
and description. Study paths, the quiz, the recent list and tags with fewer than
three cards ask not to be indexed, as do other capitalisations of a tag.

Setting `base_url` also adds:

- a canonical link on every page that should be indexed;
- `sitemap.xml`, written by `flash-cards build` under the URL prefix;
- breadcrumb data on card and topic pages, and the share image.

`robots.txt` belongs at the root of the domain, which the build does not own, so
the web server has to serve it. Name the sitemap there or submit it to the
search engine.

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

The sections that follow are those in `site.toml`, in that order. The app will
not start without the title, `Topic` and `Tags`; `check` also requires `Author`
and the `---` line. `Created` is optional, orders the recent cards page and
falls back to the file's modification time. Use `$...$` and `$$...$$` for maths.

### Diagrams

Put images in `assets/`, and link to one relative to the card, so that editor
and GitHub previews show it too:

```markdown
![A right-angled triangle with sides 3, 4 and 5](../../assets/geometry/triangle.svg)
```

- SVG, PNG, JPEG, WebP or GIF. Give an SVG a `width`, a `height` and a `viewBox`
- Draw for a white background: diagrams keep one in the dark theme
- The text in brackets describes the diagram to readers who cannot see it;
  `check` warns if it is missing
- `check` fails on an image that does not exist or is not in `assets/`,
  including one on another website

### Quiz questions

A card may end with a question and its answer:

```markdown
## Question

Solve $x^2 - 5x + 6 = 0$.

## Answer

$x = 2$ or $x = 3$.
```

The quiz asks the question without naming the card, so write it to stand on its
own. The card page keeps the answer closed until the reader opens it. A card
without these sections is quizzed the other way round: the reader sees its
summary, with the card's name blanked out, and names it. `check` fails on a card
that has one of the two sections without the other.

### AUTHORING.md

The engine does not read this file. It tells people, and AI tools that write or
review cards, what only this site knows: the audience and the level to pitch at,
the language and spelling, what each section should do, how to choose tags and
word edge descriptions, and which sources to prefer for links.

## Card skills for Claude Code

The `koysor-skills` plugin in
[repo-tools](https://github.com/koysor/repo-tools#shared-claude-code-skills-koysor-skills-plugin)
has skills that write, review and check cards in any site folder:

```bash
claude plugin marketplace add koysor/repo-tools
claude plugin install koysor-skills@repo-tools --scope user
```

## Deploy a site

[`deploy-site.yml`](.github/workflows/deploy-site.yml) is a reusable GitHub
Actions workflow. It checks the cards, builds the static site and, when
`publish` is true, copies it to a server over SSH. A site repository calls it,
at the same tag as its `pyproject.toml`:

```yaml
jobs:
  site:
    uses: koysor/flash-cards/.github/workflows/deploy-site.yml@v1.4.0
    with:
      name: my-site
      remote_dir: my-site
      live_url: https://example.com/cards/my-site/
      publish: ${{ github.event_name != 'pull_request' }}
      host_key: ${{ vars.SERVER_HOST_KEY }}
    secrets:
      ssh_host: ${{ secrets.SERVER_HOST }}
      ssh_key: ${{ secrets.SERVER_SSH_KEY }}
```

The caller needs `flash-cards` among its dependencies and a committed
`uv.lock`.

| Input | Default | Meaning |
|---|---|---|
| `name` | required | Short name, different for each site a run deploys |
| `site` | `.` | Site folder |
| `remote_dir` | required | Folder under the server user's home that holds the releases |
| `live_url` | required | Address the site is served at, checked after publishing |
| `check_paths` | `graph` | Space-separated paths under `live_url` to check besides the home page |
| `publish` | `false` | Copy the build to the server |
| `host_key` | | The server's public host key, as `ssh-ed25519 AAAA...` |
| `ssh_user` | `ec2-user` | User to sign in as |

The secrets `ssh_host` and `ssh_key` are needed only to publish.

Each publish unpacks into `~/<remote_dir>/releases/<sha>` and repoints the
`~/<remote_dir>/current` symlink at it in one rename, keeping the three newest
releases. Point the web server at `current`, trying `{path}` then `{path}.html`,
and serve `404.html` for anything missing. To roll back, repoint the link:

```bash
cd ~/<remote_dir> && ln -sfn releases/<sha> current.tmp && mv -T current.tmp current
```

Give a repository with several sites one call per site, each with its own `name`
and `remote_dir`.

## Development

```bash
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run ty check
uv run flash-cards serve tests/fixtures/demo-site --debug
```

CI also runs the deploy workflow's build on the demo site, and checks and builds
the [quant finance flash cards](https://github.com/koysor/quant-finance-flash-cards),
with each change.
