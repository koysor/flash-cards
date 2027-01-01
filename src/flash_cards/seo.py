"""
What search engines and link previews read: plain-text descriptions,
breadcrumbs and the list of pages for the sitemap.

Nothing that needs an absolute address is written unless the site sets
``base_url`` in ``site.toml``.
"""

import html
import json
import re

from flask import url_for

from flash_cards.config import Site, topic_slug

#: A tag on fewer cards than this gets a page that asks not to be indexed.
MIN_TAG_CARDS = 3

_DESCRIPTION_LENGTH = 160

# Maths as pandoc reads it, so that two prices in a sentence are left alone:
# no space inside the delimiters and no digit straight after the closing one.
_MATHS_RE = re.compile(
    r"\$\$(.+?)\$\$|(?<!\\)\$(?!\s)((?:\\.|[^$\\])+?)(?<!\s)\$(?!\d)", re.DOTALL
)

_SYMBOLS = {
    # Greek
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε",
    "varepsilon": "ε", "zeta": "ζ", "eta": "η", "theta": "θ", "vartheta": "ϑ",
    "iota": "ι", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ",
    "pi": "π", "rho": "ρ", "sigma": "σ", "tau": "τ", "upsilon": "υ",
    "phi": "φ", "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ",
    "Pi": "Π", "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
    # Operators and relations
    "times": "×", "cdot": "·", "div": "÷", "pm": "±", "mp": "∓",
    "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "ne": "≠", "neq": "≠",
    "approx": "≈", "equiv": "≡", "sim": "∼", "propto": "∝", "ll": "≪",
    "gg": "≫", "in": "∈", "notin": "∉", "subset": "⊂", "subseteq": "⊆",
    "cup": "∪", "cap": "∩", "forall": "∀", "exists": "∃", "mid": "|",
    "to": "→", "rightarrow": "→", "longrightarrow": "→", "mapsto": "↦",
    "Rightarrow": "⇒", "implies": "⇒", "iff": "⇔", "leftarrow": "←",
    "sum": "∑", "prod": "∏", "int": "∫", "partial": "∂", "nabla": "∇",
    "infty": "∞", "ldots": "…", "dots": "…", "cdots": "⋯", "top": "ᵀ",
    "perp": "⊥", "circ": "∘", "ast": "*", "star": "*", "prime": "′",
    "langle": "⟨", "rangle": "⟩", "lfloor": "⌊", "rfloor": "⌋",
    "lceil": "⌈", "rceil": "⌉", "vert": "|", "Vert": "‖", "lVert": "‖",
    "rVert": "‖", "lvert": "|", "rvert": "|",
}  # fmt: skip

#: Commands that only change how their argument looks.
_DROPPED = {
    "text", "textrm", "textbf", "textit", "mathrm", "mathbf", "mathit",
    "mathbb", "mathcal", "mathsf", "boldsymbol", "operatorname", "hat",
    "widehat", "bar", "overline", "underline", "tilde", "widetilde", "vec",
    "dot", "ddot", "left", "right", "big", "Big", "bigg", "Bigg", "bigl",
    "bigr", "Bigl", "Bigr", "displaystyle", "textstyle", "limits",
    "underbrace", "overbrace",
}  # fmt: skip

#: Commands that mark the letter they hold, as combining characters.
_ACCENTS = {"hat": "\u0302", "bar": "\u0304", "tilde": "\u0303", "dot": "\u0307"}

_ENVIRONMENT_RE = re.compile(
    r"\\begin\{[a-zA-Z*]+\}(.*?)\\end\{[a-zA-Z*]+\}", re.DOTALL
)

_SUPERSCRIPTS = str.maketrans("0123456789+-n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿ")


def _bracket(expression: str) -> str:
    """*expression*, in brackets unless it reads as one term."""
    return (
        expression
        if re.fullmatch(r"[\w.%]+|\([^()]*\)", expression)
        else f"({expression})"
    )


def _tex_to_text(tex: str) -> str:
    """A readable one-line version of the LaTeX *tex*; not a faithful one."""
    # A vector or a set of cases: its rows, in brackets.
    tex = _ENVIRONMENT_RE.sub(
        lambda m: (
            "(" + ", ".join(r.strip() for r in m[1].split("\\\\") if r.strip()) + ")"
        ),
        tex,
    )
    tex = re.sub(r"\\[,;:!> ]|\\q?quad|\\\\|[~&]", " ", tex)
    tex = re.sub(r"\\([{}%$#_|])", lambda m: {"{": "❴", "}": "❵"}.get(m[1], m[1]), tex)
    tex = re.sub(r"\\[dtc]frac", r"\\frac", tex)
    # "\\partial V" reads as one symbol.
    tex = re.sub(
        r"\\(partial|nabla|Delta|delta)(?![a-zA-Z])\s*", lambda m: _SYMBOLS[m[1]], tex
    )
    # Innermost braces first, so that nested fractions and roots come out whole.
    previous = None
    while previous != tex:
        previous = tex
        tex = re.sub(
            r"\\frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}",
            lambda m: f"{_bracket(m[1])}/{_bracket(m[2])}",
            tex,
        )
        tex = re.sub(r"\\sqrt\s*\{([^{}]*)\}", lambda m: "√" + _bracket(m[1]), tex)
        tex = re.sub(
            r"\\(?!frac|sqrt)([a-zA-Z]+)\s*\{([^{}]*)\}", _command_with_argument, tex
        )
        tex = re.sub(r"\^\s*\{([^{}]*)\}", lambda m: _superscript(m[1]), tex)
        tex = re.sub(
            r"_\s*\{([^{}]*)\}",
            lambda m: "_" + (m[1] if len(m[1]) == 1 else _bracket(m[1])),
            tex,
        )
    tex = re.sub(r"\^\s*(\\[a-zA-Z]+|[^(\s])", lambda m: _superscript(m[1]), tex)
    tex = re.sub(r"\\([a-zA-Z]+)", _command, tex)
    return tex.replace("{", "").replace("}", "").replace("❴", "{").replace("❵", "}")


def _command(match: re.Match[str]) -> str:
    """A command with no braced argument: its symbol, or else its name."""
    name = match[1]
    return "" if name in _DROPPED else _SYMBOLS.get(name, name)


def _command_with_argument(match: re.Match[str]) -> str:
    name, argument = match[1], match[2]
    if name in _ACCENTS and len(argument) == 1:
        return argument + _ACCENTS[name]
    if name in _DROPPED:
        return argument
    return f"{_SYMBOLS.get(name, name)} {argument}"


def _superscript(exponent: str) -> str:
    symbol = _SYMBOLS.get(exponent.lstrip("\\"), exponent)
    if symbol in ("ᵀ", "*", "′"):
        return symbol
    if re.fullmatch(r"[0-9+\-n]+", symbol):
        return symbol.translate(_SUPERSCRIPTS)
    return "^" + _bracket(symbol)


def plain_text(fragment: str) -> str:
    """The text of a piece of card HTML, with its maths written out in Unicode."""
    text = html.unescape(re.sub(r"<[^>]+>", "", fragment))
    text = _MATHS_RE.sub(lambda m: _tex_to_text(m[1] or m[2]), text)
    # A literal dollar sign is written "\$" in a card.
    return " ".join(text.replace("\\$", "$").split())


def shorten(text: str) -> str:
    """*text* cut at a word to fit a search result's description."""
    if len(text) <= _DESCRIPTION_LENGTH:
        return text
    cut = text[:_DESCRIPTION_LENGTH].rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:.(") + "…"


def card_title(card_name: str, html_content: str, site: Site) -> str:
    """The title of a card's page, saying what is on it."""
    content = "formula" if site.formula_re.search(html_content) else "definition"
    return f"{card_name}: {content} and explanation — {site.short_name}"


def breadcrumbs(site: Site, topic: str, card_name: str = "", card_id: str = "") -> str:
    """
    ``BreadcrumbList`` structured data for a topic page, or for a card in it,
    ready to put inside a ``<script>``; empty without ``base_url``.
    """
    if not site.base_url:
        return ""
    trail = [("Cards", url_for("main.index"))]
    if topic in site.topics:
        trail.append((topic, url_for("main.topic_page", slug=topic_slug(topic))))
    if card_id:
        trail.append((card_name, url_for("main.card_detail", card_id=card_id)))
    data = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": position,
                "name": name,
                "item": site.base_url + url,
            }
            for position, (name, url) in enumerate(trail, 1)
        ],
    }
    return (
        json.dumps(data)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )


def indexed_tags(cards: list) -> set[str]:
    """
    The tags whose pages search engines should index: one spelling of each on at
    least ``MIN_TAG_CARDS`` cards.  Tag pages ignore capitals, so ``ODE`` and
    ``ode`` are the same page twice.
    """
    uses: dict[str, dict[str, set[str]]] = {}
    for card in cards:
        for tag in {t.strip() for t in card["tags"].split(",")} - {""}:
            uses.setdefault(tag.lower(), {}).setdefault(tag, set()).add(card["id"])
    return {
        # The most used spelling; the first alphabetically if they are level.
        min(spellings, key=lambda s: (-len(spellings[s]), s))
        for spellings in uses.values()
        if len(set().union(*spellings.values())) >= MIN_TAG_CARDS
    }


def sitemap_urls(cards: list, site: Site) -> list[str]:
    """The absolute address of every page that search engines should index."""
    topics = {c["topic"] for c in cards}
    urls = [url_for("main.index"), url_for("main.formulas"), url_for("main.graph_view")]
    urls += [
        url_for("main.topic_page", slug=topic_slug(t))
        for t in site.topics
        if t in topics
    ]
    urls += [url_for("main.card_detail", card_id=c["id"]) for c in cards]
    urls += [url_for("main.tag_page", tag=t) for t in sorted(indexed_tags(cards))]
    return [site.base_url + url for url in urls]
