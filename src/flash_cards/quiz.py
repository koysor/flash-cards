"""
What the quiz shows before and after a reader asks for the answer.

A card with question and answer sections is asked its question.  Any other card
is asked for its name: the reader sees its summary with the name blanked out.
"""

import re

from flash_cards.config import Site

BLANK = '<span class="quiz-blank">_____</span>'
# Tags and maths, which are not prose.
_SKIP_RE = re.compile(r"(<[^>]*>|\$\$[\s\S]*?\$\$|\$(?!\s)[^$<\n]+?\$)")
# The words written inside maths, such as \text{VaR}.
_MATH_WORDS_RE = re.compile(r"(\\(?:text[a-z]*|mathrm|operatorname)\{)([^{}]*)(\})")
_STRONG_RE = re.compile(r"(<strong>)(.*?)(</strong>)", re.DOTALL)
_MINOR_WORDS = frozenset("a an and as at by for from in of on or the to with".split())


def section(html: str, pattern: re.Pattern[str]) -> str:
    """The body of a section of a card's HTML, given its pattern, or ``""``."""
    match = pattern.search(html)
    return match[2].strip() if match else ""


def hide_answer(html: str, site: Site) -> str:
    """A card's HTML with its answer closed until the reader opens it."""
    if not section(html, site.question_re):
        return html
    return site.answer_re.sub(
        lambda m: (
            f'{m[1]}<details class="card-answer"><summary>Show answer</summary>'
            f"{m[2]}</details>\n"
        ),
        html,
        count=1,
    )


def _words(name: str) -> list[str]:
    """The words of a card's *name*, without anything in brackets."""
    return [w for w in re.split(r"[\s\-]+", re.sub(r"\([^)]*\)", "", name)) if w]


def _name_pattern(name: str) -> re.Pattern[str] | None:
    """Matches the ways a summary is likely to write the card's *name*."""
    words = _words(name)
    # Any run of two or more of its words, such as "parameter estimation" ...
    phrases = [words] + [
        words[i:j]
        for i in range(len(words))
        for j in range(i + 2, len(words) + 1)
        if not {words[i].lower(), words[j - 1].lower()} & _MINOR_WORDS
    ]
    # ... and an abbreviation in brackets, though not a qualifier like "(Greeks)".
    phrases += [
        [short]
        for short in re.findall(r"\(([^)\s]+)\)", name)
        if sum(c.isupper() for c in short) > 1
    ]
    patterns = []
    for phrase in sorted(filter(None, phrases), key=len, reverse=True):
        # "Tree Diagrams" also hides "tree diagram", and the reverse.
        last = phrase[-1]
        if len(last) > 3 and last.endswith("s") and not last.endswith("ss"):
            phrase = [*phrase[:-1], last[:-1]]
        patterns.append(r"[\s\-]+".join(map(re.escape, phrase)) + r"(?:e?s)?")
    if not patterns:
        return None
    return re.compile(rf"(?<![\w\\])(?:{'|'.join(patterns)})(?!\w)", re.IGNORECASE)


def _blank_opening(html: str, name: str) -> str:
    """Blank the name's first word where the summary opens with it."""
    words = _words(name)
    if not words or len(words[0]) < 4 or words[0].lower() in _MINOR_WORDS:
        return html
    tags = r"(?:<[^>]+>\s*)*"
    return re.sub(
        rf"^(\s*{tags}(?:(?:A|An|The)\s+)?{tags}){re.escape(words[0])}(?![\w-])",
        lambda m: m[1] + BLANK,
        html,
        flags=re.IGNORECASE,
    )


def _stems(text: str) -> set[str]:
    return {
        w[:5]
        for w in re.findall(r"\w+", text.lower())
        if len(w) > 2 and w not in _MINOR_WORDS
    }


def blank_name(html: str, name: str) -> str:
    """*html* with *name* replaced by blanks, including any bold form of it."""
    stems = _stems(name)
    # A bold term sharing a word with the name is the name said another way.
    html = _STRONG_RE.sub(
        lambda m: m[1] + BLANK + m[3] if stems & _stems(m[2]) else m[0], html
    )
    pattern = _name_pattern(name)
    if pattern is None:
        return html
    parts = _SKIP_RE.split(html)
    for index, part in enumerate(parts):
        if index % 2 == 0:
            parts[index] = pattern.sub(BLANK, part)
        elif part.startswith("$"):
            parts[index] = _MATH_WORDS_RE.sub(
                lambda m: m[1] + pattern.sub("?", m[2]) + m[3], part
            )
    return _blank_opening("".join(parts), name)
