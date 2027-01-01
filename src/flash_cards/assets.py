"""
Diagrams and other images that a site's cards show.

They live in the site's ``assets/`` folder, and a card links to one relative to
its own file, as Markdown previews expect::

    ![A right-angled triangle](../../assets/geometry/triangle.svg)

The address a page needs depends on the URL prefix the site is served under, so
the loader stores ``asset:geometry/triangle.svg`` and ``with_asset_urls`` fills
in the real address when a page is rendered.
"""

import os
import re
from html import escape
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from flask import url_for

from flash_cards.config import Site

IMAGE_SUFFIXES = (".gif", ".jpeg", ".jpg", ".png", ".svg", ".webp")

#: Marks the source of an image in stored card HTML.
_SCHEME = "asset:"
_STORED_SRC_RE = re.compile(rf'src="{_SCHEME}([^"]*)"')


def is_external(src: str) -> bool:
    """Whether *src* names another server or inline data, not a file of the site."""
    return bool(urlsplit(src).scheme) or src.startswith("//")


def asset_name(src: str, card: Path, site: Site) -> str | None:
    """
    The path under ``assets/`` that *src*, written in the card file *card*,
    points at, or None if it points anywhere else.  The file need not exist.
    """
    target = Path(os.path.normpath(card.resolve().parent / unquote(src)))
    if not target.is_relative_to(site.assets_dir):
        return None
    return target.relative_to(site.assets_dir).as_posix()


def stored_src(name: str) -> str:
    """The image source to keep in stored HTML for the asset *name*."""
    return _SCHEME + quote(name)


def with_asset_urls(html: str) -> str:
    """Give each stored image in *html* its address; needs a request context."""

    def address(match: re.Match[str]) -> str:
        url = url_for("main.asset", filename=unquote(match[1]))
        return f'src="{escape(url)}"'

    return _STORED_SRC_RE.sub(address, html)
