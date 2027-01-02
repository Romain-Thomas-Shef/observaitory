"""Askully: findings posted for scientists to help check, read from its list of posts and the
page of each new post.

Askully has no API, and its feed holds only the latest posts without saying how the work was
generated, so its pages are read: the whole list once a day, and each post once (spec.md §4).
What is counted, and why, is in docs/sources/askully.md.
"""

import hashlib
import html
import json
import re
import time
from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx

from pipeline import ai_models
from pipeline.config import Source
from pipeline.http import get
from pipeline.records import Record
from pipeline.sources.base import Listing, RawRecord

SITE = "https://askully.org"
LIST = f"{SITE}/posts/"
PAUSE = 1.0  # seconds between pages
LISTINGS = 3  # tries at a complete list, as posts can arrive while we read
READ = "2"  # what we read from each post's page; a new version reads every page once
# Askully's domains, which follow arXiv's, as our fields. Astrophysics is astronomy.
FIELDS = {
    "Computer Science": "computer_science",
    "Economics": "economics",
    "Electrical Engineering and Systems Science": "electrical_engineering",
    "Mathematics": "mathematics",
    "Physics": "physics",
    "Quantitative Biology": "biology",
    "Quantitative Finance": "finance",
    "Statistics": "statistics",
}
# "Also posted at" links, given by the submitter, to places where the post is the same work.
# An arXiv link there is an earlier preprint by the same author, not this work, so it is left out.
_SAME_WORK = re.compile(
    r"^https?://(?:www\.)?(?:skydex\.org|earthdex\.org|pastdex\.org|palomar-registry\.org|hexagonmath\.org|"
    r"github\.com/openai/math|doi\.org|zenodo\.org)/",
    re.I,
)
_ENTRY = re.compile(r'<li class="post-entry">(.*?)</li>\s*(?=<li class="post-entry">|</ul>)', re.S)
_COUNT = re.compile(r"Showing\s+\d+\D+\d+\s+of\s+(\d+)\s+posts?")
_OLDER = re.compile(r'<a href="\?page=(\d+)">\s*Older')
_DAY = re.compile(r"Posted on (\d{1,2} \w+ \d{4})")

sleep: Callable[[float], None] = time.sleep


class IncompleteList(RuntimeError):
    """The posts listed do not match the total the site gives."""


def fetch(
    source: Source, known: Mapping[str, str | None], client: httpx.Client, now: datetime
) -> Listing:
    """Read the list of posts, and the page of each new or changed one.

    Authors are only counted; their names are never stored."""
    posts = _complete_list(client)
    listed: dict[str, str | None] = {}
    changed: list[RawRecord] = []
    first_day: dict[str, date] = {}
    for post in posts:
        kept = {"title": post["title"], "domain": post["domain"]}
        fingerprint = f"{_hash(kept)}:{READ}"
        record_id = f"{source.key}:{post['id']}"
        listed[record_id] = fingerprint
        if known.get(record_id) == fingerprint:
            continue
        page = get(client, f"{LIST}{post['id']}/").text
        sleep(PAUSE)
        posted = _posted(page)
        kept |= {"ai": _declared_ai(page), "links": _links(page)}
        changed.append(
            RawRecord(
                source_id=post["id"],
                text=json.dumps(kept, ensure_ascii=False),
                fingerprint=fingerprint,
                published_at=posted,
                fetched_at=now,
                subfield=_category(post["domain"]),
            )
        )
        author = post["author"].lower()
        first_day[author] = min(posted.date(), first_day.get(author, posted.date()))
    return Listing(
        listed=listed,
        changed=changed,
        contributors=len({post["author"].lower() for post in posts if post["author"]}) or None,
        # Only a first run reads every post, which is what the past needs.
        contributor_history={} if known else _history(first_day, now),
        credits={
            f"{source.key}:{post['id']}": (post["author"].lower(),)
            for post in posts
            if post["author"]
        },
    )


def to_records(source: Source, raw: RawRecord) -> Iterator[Record]:
    """Turn one post into a record. Its authors, status and checks were never kept."""
    post = json.loads(raw.text)
    domain = post["domain"].split("›")[0].strip()
    astro = "(astro-ph" in post["domain"]
    yield Record(
        record_id=f"{source.key}:{raw.source_id}",
        source=source.key,
        source_id=raw.source_id,
        url=f"{LIST}{raw.source_id}/",
        title=post["title"],
        field="astronomy" if astro else FIELDS.get(domain, source.field),
        subfield=raw.subfield,
        kind="result",
        identifiers=[f"original: {link}" for link in post["links"]],
        ai_models=post["ai"],
        published_at=raw.published_at,
        fetched_at=raw.fetched_at,
        fingerprint=raw.fingerprint,
    )


def _complete_list(client: httpx.Client) -> list[dict[str, str]]:
    """List every post, again if one arrived or left while the list was read."""
    for attempt in range(1, LISTINGS + 1):
        try:
            return _list_posts(client)
        except IncompleteList:
            if attempt == LISTINGS:
                raise
    raise AssertionError("unreachable")


def _list_posts(client: httpx.Client) -> list[dict[str, str]]:
    """Every post, from each page of the list."""
    posts: list[dict[str, str]] = []
    totals: set[int] = set()
    number = 1
    while True:
        page = get(client, LIST if number == 1 else f"{LIST}?page={number}").text
        sleep(PAUSE)
        posts += _entries(page)
        count = _COUNT.search(page)
        if count is None:
            raise ValueError("Askully's list no longer says how many posts there are")
        totals.add(int(count[1]))
        older = _OLDER.search(page)
        # Only ever the next page, so that a wrong link cannot keep us reading.
        if older is None or int(older[1]) != number + 1:
            break
        number += 1
    # A list cut short would look like posts being removed, so it is refused instead. The list is
    # newest first, so a post arriving or leaving while we read shifts the pages.
    if totals != {len(posts)} or len({p["id"] for p in posts}) != len(posts):
        reported = " then ".join(str(total) for total in sorted(totals))
        raise IncompleteList(f"listed {len(posts)} posts, but Askully reports {reported}")
    return posts


def _entries(page: str) -> list[dict[str, str]]:
    """The posts on one page of the list, each with its title, domain and author's name."""
    posts = []
    for entry in _ENTRY.findall(page):
        author = re.search(r'class="post-authors">.*?<a [^>]*>(.*?)</a>', entry, re.S)
        domain = re.search(r'class="post-subjects">.*?</span>(.*?)</div>', entry, re.S)
        posts.append(
            {
                "id": re.search(r'class="post-id" href="/posts/([^/"]+)/"', entry)[1],
                "title": _text(re.search(r'class="post-title"><a [^>]*>(.*?)</a>', entry, re.S)[1]),
                "domain": _text(domain[1]) if domain else "",
                "author": _text(author[1]) if author else "",
            }
        )
    return posts


def _posted(page: str) -> datetime:
    """The day the post was posted; only the day is given, so it counts from its start, in UTC."""
    day = _DAY.search(page)
    if day is None:
        raise ValueError("a post's page no longer says when it was posted")
    return datetime.strptime(day[1], "%d %B %Y").replace(tzinfo=UTC)


def _declared_ai(page: str) -> list[str]:
    """The known names in "How was this work generated?" (spec.md §7.1)."""
    section = re.search(r"How was this work generated\?</dt>\s*<dd>(.*?)</dd>", page, re.S)
    text = _text(section[1]) if section else ""
    return ai_models.find_in_text(ai_models.default(), text) if text else []


def _links(page: str) -> list[str]:
    """The "Also posted at" links that are the same work."""
    box = re.search(r"<h3>Also posted at</h3>(.*?)</div>", page, re.S)
    links = re.findall(r'href="([^"]+)"', box[1]) if box else []
    return [html.unescape(link) for link in links if _SAME_WORK.match(html.unescape(link))]


def _category(domain: str) -> str | None:
    """The subcategory, such as "Combinatorics (math.CO)", or the domain if there is none."""
    parts = [part.strip() for part in domain.split("›")]
    return parts[-1] or None


def _history(first_day: Mapping[str, date], now: datetime) -> dict[date, int]:
    """Count the authors who had posted by the end of each day. Only numbers are returned."""
    if not first_day:
        return {}
    new = Counter(first_day.values())
    history, total, day = {}, 0, min(new)
    while day <= now.astimezone(UTC).date():
        total += new[day]
        history[day] = total
        day += timedelta(days=1)
    return history


def _text(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def _hash(kept: Mapping[str, Any]) -> str:
    text = json.dumps(kept, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:16]
