"""Check every URL in a site's ``resources.json``.

Sends async HEAD requests (falling back to GET on 405) to every URL.
YouTube videos and playlists are looked up through YouTube's oEmbed endpoint
instead, because the page of a removed video still returns 200 OK.

A site lists hosts that block automated requests under ``unchecked_domains`` in
``site.toml``; their links are not requested.
"""

import asyncio
import json
import subprocess
from urllib.parse import urlparse

import aiohttp

from flash_cards.config import Site

CONCURRENCY = 20
# Wikipedia answers 429 when hit with the full concurrency, so cap each host.
HOST_CONCURRENCY = 4
MAX_ATTEMPTS = 4
RETRY_STATUSES = {429, 500, 502, 503, 504}
YOUTUBE_OEMBED = "https://www.youtube.com/oembed"
_host_semaphores: dict[str, asyncio.Semaphore] = {}


def _host_semaphore(host: str) -> asyncio.Semaphore:
    """One semaphore per host, created lazily inside the running event loop."""
    return _host_semaphores.setdefault(host, asyncio.Semaphore(HOST_CONCURRENCY))


TIMEOUT = aiohttp.ClientTimeout(total=20)
ENGINE_URL = "https://github.com/koysor/flash-cards"


def resources_staged(site: Site) -> bool:
    """Return True if the site's resources.json is in the git staging area."""
    try:
        result = subprocess.run(
            ["git", "diff", "--cached", "--name-only", "--relative"],
            cwd=site.root,
            capture_output=True,
            text=True,
            check=True,
        )
        return "resources.json" in result.stdout.splitlines()
    except subprocess.CalledProcessError, FileNotFoundError:
        # Not in a git repo or git not available — run anyway
        return True


def staged_changes(site: Site) -> dict:
    """
    Cards whose entry in the staged resources.json differs from the last commit.

    Reads the git index rather than the working tree, so it checks exactly what
    is about to be committed. Deleted cards have no links left to check.
    """

    def committed(revision: str) -> dict:
        result = subprocess.run(
            ["git", "show", f"{revision}:./{site.resources_path.name}"],
            cwd=site.root,
            capture_output=True,
            encoding="utf-8",
        )
        # A missing file (the first commit of it) counts as empty.
        return json.loads(result.stdout) if result.returncode == 0 else {}

    before = committed("HEAD")
    return {
        card: entry
        for card, entry in committed("").items()
        if before.get(card) != entry
    }


def _is_youtube_item(url: str) -> bool:
    """True for a YouTube video or playlist, which oEmbed can look up."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host == "youtu.be":
        return True
    if host != "youtube.com" and not host.endswith(".youtube.com"):
        return False
    return parsed.path in ("/watch", "/playlist")


async def check_url(
    session: aiohttp.ClientSession,
    semaphore: asyncio.Semaphore,
    card_id: str,
    category: str,
    entry: dict,
    unchecked: tuple[str, ...] = (),
) -> tuple[str, str, str, str, bool]:
    """Check a single URL. Returns (card_id, category, title, url, ok)."""
    url = entry["url"]
    title = entry["title"]

    host = (urlparse(url).hostname or "").lower()
    if any(host == d or host.endswith("." + d) for d in unchecked):
        return card_id, category, title, url, True

    youtube = _is_youtube_item(url)
    async with semaphore, _host_semaphore(host):
        ok = False
        for attempt in range(MAX_ATTEMPTS):
            retry_after = 0.0
            try:
                request = (
                    session.get(YOUTUBE_OEMBED, params={"url": url, "format": "json"})
                    if youtube
                    else session.head(url, allow_redirects=True)
                )
                async with request as resp:
                    status = resp.status
                    if status == 405 and not youtube:
                        async with session.get(url, allow_redirects=True) as resp2:
                            status = resp2.status
                            resp = resp2
                    # oEmbed answers 401 for a video that exists but cannot be
                    # embedded, and 400, 403 or 404 for a missing or private one.
                    ok = status < 400 or (youtube and status == 401)
                    if status in RETRY_STATUSES:
                        retry_after = float(resp.headers.get("Retry-After", 0) or 0)
            except aiohttp.ClientError, asyncio.TimeoutError:
                ok, status = False, None

            # A rate limit or transient server error is not a broken link: back off and retry.
            if ok or (status is not None and status not in RETRY_STATUSES):
                break
            await asyncio.sleep(min(max(retry_after, 2**attempt), 30))

    return card_id, category, title, url, ok


async def check_all(resources: dict, site: Site) -> int:
    """Check every URL in *resources* and report; return the exit status."""
    tasks = []
    semaphore = asyncio.Semaphore(CONCURRENCY)
    agent = (
        f"Mozilla/5.0 (compatible; URLValidator/1.0; +{site.repository or ENGINE_URL})"
    )
    headers = {"User-Agent": agent}

    async with aiohttp.ClientSession(headers=headers, timeout=TIMEOUT) as session:
        for card_id, sections in resources.items():
            if not isinstance(sections, dict):
                continue
            for category, entries in sections.items():
                if not isinstance(entries, list):
                    continue
                for entry in entries:
                    if not isinstance(entry, dict) or "url" not in entry:
                        continue
                    tasks.append(
                        check_url(
                            session,
                            semaphore,
                            card_id,
                            category,
                            entry,
                            site.unchecked_domains,
                        )
                    )

        results = await asyncio.gather(*tasks)

    failures = [r for r in results if not r[4]]
    passed = len(results) - len(failures)

    if failures:
        print(f"\n\033[31m{len(failures)} broken URL(s) found:\033[0m\n")
        for card_id, category, title, url, _ in failures:
            print(f"  [{card_id}] ({category}) {title}")
            print(f"    {url}\n")
        print(f"{passed}/{len(results)} URLs OK, {len(failures)} FAILED")
        return 1

    print(f"\033[32m{passed}/{len(results)} URLs OK\033[0m")
    return 0


def run(
    site: Site, *, force: bool = False, card: str | None = None, changed: bool = False
) -> int:
    """
    Check the site's links and return the process exit status.

    With *changed*, only the cards changed in the staged ``resources.json``.
    Otherwise *card* limits the check to one card, and without *card* or *force*
    nothing is checked unless ``resources.json`` is staged.
    """
    if changed:
        resources = staged_changes(site)
        print(f"Checking the links of {len(resources)} changed card(s)")
    else:
        # Naming a card is an explicit request, so it ignores git staging.
        if card is None and not force and not resources_staged(site):
            print("resources.json not staged — skipping URL validation")
            return 0
        try:
            resources = json.loads(site.resources_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            print(f"Error reading resources.json: {error}")
            return 1
        if card is not None:
            if card not in resources:
                print(f"No resources for card '{card}' in resources.json")
                return 1
            resources = {card: resources[card]}

    return asyncio.run(check_all(resources, site))
