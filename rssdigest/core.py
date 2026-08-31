"""Feed parsing helpers for rssdigest."""

from __future__ import annotations

import datetime as dt
import hashlib
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from pathlib import Path

ATOM = '{http://www.w3.org/2005/Atom}'
DURATION_RE = re.compile(r'^(\d+)([mhdw])$')
UNIT_SECONDS = {'m': 60, 'h': 3600, 'd': 86400, 'w': 604800}


class FeedError(ValueError):
    """Raised when a feed document cannot be parsed."""


@dataclass(frozen=True)
class Item:
    feed: str
    title: str
    link: str
    published: dt.datetime
    summary: str = ''

    @property
    def fingerprint(self) -> str:
        seed = f'{self.link}|{self.title}'.strip().lower().encode('utf-8')
        return hashlib.sha1(seed).hexdigest()


def parse_since(value: str) -> dt.timedelta:
    match = DURATION_RE.match(value.strip())
    if match is None:
        raise ValueError(f'bad duration {value!r}, try 90m, 24h or 7d')
    amount = int(match.group(1))
    if amount <= 0:
        raise ValueError('duration must be positive')
    return dt.timedelta(seconds=amount * UNIT_SECONDS[match.group(2)])


def read_feed_list(path: Path) -> list[str]:
    entries = []
    for raw in path.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if line and not line.startswith('#'):
            entries.append(line)
    return entries


def _clean(text: str | None) -> str:
    return ' '.join((text or '').split())


def _first_text(node: ET.Element, *tags: str) -> str:
    for tag in tags:
        found = node.find(tag)
        if found is not None:
            value = _clean(''.join(found.itertext()))
            if value:
                return value
    return ''


def _parse_date(raw: str) -> dt.datetime | None:
    if not raw:
        return None
    try:
        stamp = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        try:
            stamp = dt.datetime.fromisoformat(raw.replace('Z', '+00:00'))
        except ValueError:
            return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=dt.timezone.utc)
    return stamp.astimezone(dt.timezone.utc)


def _atom_items(root: ET.Element, source: str) -> list[Item]:
    items = []
    for entry in root.findall(f'{ATOM}entry'):
        link = ''
        for node in entry.findall(f'{ATOM}link'):
            if node.get('rel', 'alternate') == 'alternate':
                link = node.get('href', '')
                break
        published = _parse_date(_first_text(entry, f'{ATOM}published', f'{ATOM}updated'))
        if published is None:
            continue
        title = _first_text(entry, f'{ATOM}title') or '(untitled)'
        summary = _first_text(entry, f'{ATOM}summary', f'{ATOM}content')[:280]
        items.append(Item(source, title, link, published, summary))
    return items


def _rss_items(root: ET.Element, source: str) -> list[Item]:
    channel = root.find('channel')
    if channel is None:
        raise FeedError(f'{source}: no channel element')
    items = []
    for node in channel.findall('item'):
        published = _parse_date(_first_text(node, 'pubDate', 'date'))
        if published is None:
            continue
        title = _first_text(node, 'title') or '(untitled)'
        items.append(Item(source, title, _first_text(node, 'link'), published, _first_text(node, 'description')[:280]))
    return items


def parse_document(xml_text: str, source: str) -> list[Item]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise FeedError(f'{source}: {exc}') from exc
    if root.tag == f'{ATOM}feed':
        return _atom_items(root, source)
    return _rss_items(root, source)


def within_window(items: list[Item], window: dt.timedelta, now: dt.datetime) -> list[Item]:
    cutoff = now - window
    return [item for item in items if item.published >= cutoff]
