"""Update the stats line and per-topic card counts in a site's README.md.

The README needs a line ``N cards · N topics · N concept connections`` and may
have a table with rows ``| Topic | N | …``.  A site without a README is skipped.
"""

import json
import re

from flash_cards.config import Site

TOPIC_RE = re.compile(r"^\*\*Topic:\*\*\s*(.+)$", re.MULTILINE)
ROW_RE = re.compile(r"^\| ([^|]+?) \| \d+ \| ", re.MULTILINE)

STATS_RE = re.compile(
    r"^\d+ cards · \d+ topics · \d+ concept connections$", re.MULTILINE
)


def update(site: Site) -> None:
    readme = site.root / "README.md"
    if not readme.is_file():
        print(f"No README.md in {site.root} — nothing to update")
        return
    cards = list(site.cards_dir.rglob("*.md"))
    topics = {p.parent.name for p in cards}
    edges = (
        json.loads(site.edges_path.read_text(encoding="utf-8"))
        if site.edges_path.exists()
        else []
    )

    new_line = (
        f"{len(cards)} cards · {len(topics)} topics · {len(edges)} concept connections"
    )

    counts: dict[str, int] = {}
    for p in cards:
        m = TOPIC_RE.search(p.read_text(encoding="utf-8"))
        if m:
            counts[m.group(1).strip()] = counts.get(m.group(1).strip(), 0) + 1

    text = readme.read_text(encoding="utf-8")
    listed = set(ROW_RE.findall(text))
    for topic in sorted(set(counts) - listed):
        print(
            f"WARNING: topic '{topic}' has cards but no row in the README topic table"
        )
    text = ROW_RE.sub(
        lambda m: (
            f"| {m.group(1)} | {counts[m.group(1)]} | "
            if m.group(1) in counts
            else m.group(0)
        ),
        text,
    )
    if not STATS_RE.search(text):
        print("WARNING: stats line not found in README.md — skipping")
        return

    updated = STATS_RE.sub(new_line, text)
    if updated == readme.read_text(encoding="utf-8"):
        print(f"README stats already up to date: {new_line}")
        return

    readme.write_text(updated, encoding="utf-8")
    print(f"README stats updated: {new_line}")
