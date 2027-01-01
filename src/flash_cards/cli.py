"""
The ``flash-cards`` command.

Every subcommand works on a *site folder* (one holding ``site.toml``), which
defaults to the current directory.
"""

import argparse
import os
import secrets
import sys
from pathlib import Path

from flash_cards import checks, create_app, hooks, links, stats
from flash_cards.config import load_site
from flash_cards.static_site import BuildError, build


def _secret_key() -> None:
    """``create_app()`` insists on a key; none of these commands needs a stable one."""
    os.environ.setdefault("SECRET_KEY", secrets.token_hex(32))


def _serve(args: argparse.Namespace) -> int:
    _secret_key()
    app = create_app(args.site)
    app.run(port=args.port, debug=args.debug)
    return 0


def _build(args: argparse.Namespace) -> int:
    if os.environ.get("ALLOW_EDGE_EDIT") == "1":
        print("unset ALLOW_EDGE_EDIT: edit mode puts edit forms in the pages")
        return 2
    _secret_key()
    app = create_app(args.site)
    site = app.config["SITE"]
    prefix = site.url_prefix if args.prefix is None else args.prefix
    out = (args.out or site.root / "dist").resolve()
    try:
        result = build(app, out, prefix)
    except BuildError as e:
        print(f"Static build failed: {e}", file=sys.stderr)
        return 1
    print(
        f"Rendered {result.pages} pages into {result.out}: "
        f"{result.files} files, {result.bytes / 1e6:.0f} MB, {result.seconds:.0f} s"
    )
    return 0


def _check(args: argparse.Namespace) -> int:
    return checks.run(load_site(args.site), args.paths)


def _check_urls(args: argparse.Namespace) -> int:
    return links.run(
        load_site(args.site), force=args.force, card=args.card, changed=args.changed
    )


def _update_stats(args: argparse.Namespace) -> int:
    stats.update(load_site(args.site))
    return 0


def _install_hooks(args: argparse.Namespace) -> int:
    return hooks.install([load_site(s) for s in args.sites or [Path(".")]])


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="flash-cards", description="Serve, build and check flash card sites."
    )
    commands = parser.add_subparsers(required=True, metavar="command")

    def command(name: str, func, help: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=help, description=help)
        sub.set_defaults(func=func)
        return sub

    def site_argument(sub: argparse.ArgumentParser) -> None:
        sub.add_argument(
            "site",
            nargs="?",
            type=Path,
            default=Path("."),
            help="site folder, holding site.toml (default: current directory)",
        )

    sub = command("serve", _serve, "Run the site on a local development server.")
    site_argument(sub)
    sub.add_argument("--port", type=int, default=int(os.environ.get("PORT", 5000)))
    sub.add_argument("--debug", action="store_true", help="reload on code changes")

    sub = command("build", _build, "Render the site to static files.")
    site_argument(sub)
    sub.add_argument("--out", type=Path, help="output directory (default: SITE/dist)")
    sub.add_argument("--prefix", help="URL prefix (default: url_prefix in site.toml)")

    sub = command("check", _check, "Check cards and edges against the authoring rules.")
    site_argument(sub)
    sub.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="cards or folders to check (default: every card, and the edges)",
    )

    sub = command("check-urls", _check_urls, "Check the links in resources.json.")
    site_argument(sub)
    sub.add_argument(
        "--force", action="store_true", help="check even if nothing is staged"
    )
    scope = sub.add_mutually_exclusive_group()
    scope.add_argument("--card", metavar="ID", help="check one card's links only")
    scope.add_argument(
        "--changed",
        action="store_true",
        help="check only the cards changed in the staged resources.json",
    )

    sub = command("update-stats", _update_stats, "Update the counts in README.md.")
    site_argument(sub)

    sub = command(
        "install-hooks", _install_hooks, "Install the pre-commit hook for some sites."
    )
    sub.add_argument("sites", nargs="*", type=Path, help="site folders (default: .)")

    return parser


def main(arguments: list[str] | None = None) -> int:
    args = _parser().parse_args(arguments)
    try:
        return args.func(args)
    except ValueError as e:  # a bad site.toml, card or JSON file
        print(f"Error: {e}", file=sys.stderr)
        return 1
