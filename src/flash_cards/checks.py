"""
Check a site's cards and edges against the rules that need no judgement.

Errors make ``flash-cards check`` fail, so that a site's tests or deploy can
block on them.  Warnings are style limits that are only reported.  Whether a
card is correct is left to human or AI review.
"""

import json
import re
from pathlib import Path

from flash_cards.assets import IMAGE_SUFFIXES, asset_name, is_external
from flash_cards.config import Site
from flash_cards.loader import parse_images

MAX_SECTION_WORDS = 150
MIN_TAGS, MAX_TAGS = 3, 6

_AMERICAN_RE = re.compile(
    # The lookbehind skips compounds such as the library name scikit-optimize.
    r"(?<![-\w])(?:normaliz(?:e|ed|es|ing|ation)|colors?|colored|behaviors?|"
    r"behavioral|recogniz\w*|modeling|modeled|centers?|centered|analyz\w*|"
    r"optimiz\w*|initializ\w*|visualiz\w*)\b",
    re.IGNORECASE,
)
# Code, maths and link targets are not prose.
_NOT_PROSE_RE = re.compile(
    r"```.*?```|`[^`\n]*`|\$\$.*?\$\$|(?<!\\)\$[^$\n]+?(?<!\\)\$|\]\([^)\n]*\)",
    re.DOTALL,
)
_INLINE_MATH_RE = re.compile(r"(?<!\\)\$([^$\n]+?)(?<!\\)\$")


def _field(text: str, name: str) -> str | None:
    match = re.search(rf"^\*\*{name}:\*\*[ \t]*(\S.*?)\s*$", text, re.MULTILINE)
    return match[1] if match else None


def _missing_sections(text: str, site: Site) -> list[str]:
    """Required ``##`` headings that are absent or out of order.

    Extra headings are allowed, and a longer heading that starts with the formula
    section's name, such as "Key Formulae (...)", counts as that section.
    """
    headings = iter(re.findall(r"^## (.+?)\s*$", text, re.MULTILINE))
    missing = []
    for section in site.required_sections:
        remaining = list(headings)
        for index, heading in enumerate(remaining):
            if heading == section or (
                section == site.formula_section and heading.startswith(section)
            ):
                headings = iter(remaining[index + 1 :])
                break
        else:
            missing.append(section)
            headings = iter(remaining)
    return missing


def _check_images(text: str, card: Path, site: Site) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    for src, description in parse_images(text):
        name = None if is_external(src) else asset_name(src, card, site)
        if name is None:
            errors.append(f"image '{src}' is not a file in the site's assets/ folder")
        elif not name.lower().endswith(IMAGE_SUFFIXES):
            errors.append(f"image '{src}' is not one of {', '.join(IMAGE_SUFFIXES)}")
        elif not (site.assets_dir / name).is_file():
            errors.append(f"image '{src}' does not exist")
        if not description:
            warnings.append(f"image '{src}' has no description")
    return errors, warnings


def check_card(
    text: str, site: Site, path: Path | None = None
) -> tuple[list[str], list[str]]:
    """
    Return ``(errors, warnings)`` for the Markdown source of one card.

    Images are linked relative to the card file *path*, by default one in a
    topic folder of ``cards/``.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not re.search(r"^# \S", text, re.MULTILINE):
        errors.append("no '# Title' line")
    for name in ("Topic", "Tags", "Author"):
        if _field(text, name) is None:
            errors.append(f"no **{name}:** field")
    if _field(text, "Level") is not None:
        errors.append("**Level:** is not a recognised field")
    if not re.search(r"^---\s*$", text, re.MULTILINE):
        errors.append("no '---' line after the metadata")
    for section in _missing_sections(text, site):
        errors.append(f"section '## {section}' is missing or out of order")
    headings = re.findall(r"^## (.+?)\s*$", text, re.MULTILINE)
    pair = (site.question_section, site.answer_section)
    if (pair[0] in headings) != (pair[1] in headings):
        errors.append(f"'## {pair[0]}' and '## {pair[1]}' must be used together")

    topic = _field(text, "Topic")
    if topic is not None and topic not in site.topics:
        errors.append(f"unknown topic '{topic}'")

    tags = _field(text, "Tags")
    if tags is not None:
        values = [tag.strip() for tag in tags.split(",")]
        if not all(values):
            errors.append("empty tag")
        if not MIN_TAGS <= len(values) <= MAX_TAGS:
            warnings.append(f"{len(values)} tags (aim for {MIN_TAGS} to {MAX_TAGS})")

    prose = _NOT_PROSE_RE.sub(" ", text)
    for line in prose.splitlines():
        # A line may name the American form on purpose ("Color in American English").
        if "American" not in line:
            errors.extend(
                f"American spelling '{m[0]}'" for m in _AMERICAN_RE.finditer(line)
            )
    if re.search(r"\\\(|(?<!\\)\\\[", prose):
        errors.append(r"use $...$ and $$...$$, not \(...\) or \[...\]")

    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        for formula in _INLINE_MATH_RE.findall(line):
            if re.search(r"(?<!\\)\|", formula):
                errors.append(f"bare '|' in table maths: ${formula}$")
            if r"\begin{" in formula:
                errors.append(rf"\begin{{...}} in table maths: ${formula}$")

    parts = re.split(r"^## (.+?)\s*$", text, flags=re.MULTILINE)
    for heading, body in zip(parts[1::2], parts[2::2]):
        words = len(body.split())
        if words > MAX_SECTION_WORDS:
            warnings.append(f"'{heading}' has {words} words")

    card = path or site.cards_dir / "topic" / "card.md"
    image_errors, image_warnings = _check_images(text, card, site)
    return errors + image_errors, warnings + image_warnings


def check_edges(site: Site) -> list[str]:
    """Errors in ``edges.json``: links to missing cards and repeated pairs."""
    if not site.edges_path.is_file():
        return []
    cards = {
        p.relative_to(site.cards_dir).with_suffix("").as_posix()
        for p in site.cards_dir.rglob("*.md")
    }
    errors: list[str] = []
    seen: set[tuple[str, str]] = set()
    for edge in json.loads(site.edges_path.read_text(encoding="utf-8")):
        pair = (edge["source"], edge["target"])
        errors.extend(f"unknown card '{c}'" for c in pair if c not in cards)
        if pair in seen:
            errors.append(f"repeated edge {pair[0]} -> {pair[1]}")
        seen.add(pair)
    return errors


def run(site: Site, targets: list[Path]) -> int:
    """
    Check the cards under *targets* (every card, and the edges, if empty),
    print the findings and return the process exit status.
    """
    paths: list[Path] = []
    for target in targets or [site.cards_dir]:
        found = sorted(target.rglob("*.md")) if target.is_dir() else [target]
        if not found or not all(path.is_file() for path in found):
            print(f"No cards at {target}")
            return 2
        paths.extend(found)

    failed = warned = 0
    for path in paths:
        errors, warnings = check_card(path.read_text(encoding="utf-8"), site, path)
        failed += bool(errors)
        warned += bool(warnings)
        # Warnings across the whole collection would bury the errors.
        shown = warnings if targets else []
        if errors or shown:
            print(path.as_posix())
            for error in errors:
                print(f"  error: {error}")
            for warning in shown:
                print(f"  warning: {warning}")

    edge_errors = [] if targets else check_edges(site)
    if edge_errors:
        print(site.edges_path.as_posix())
        for error in edge_errors:
            print(f"  error: {error}")

    print(f"Checked {len(paths)} cards: {failed} with errors, {warned} with warnings")
    return 1 if failed or edge_errors else 0
