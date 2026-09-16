"""Command line entry point for rssdigest."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib import error as urllib_error
from urllib import request as urllib_request

from .core import (
    FeedError,
    SeenStore,
    parse_document,
    parse_since,
    read_feed_list,
    render_digest,
    within_window,
)

USER_AGENT = 'rssdigest/0.1'
TIMEOUT = 10


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='rssdigest', description='Collect feed items into a Markdown digest.')
    parser.add_argument('feeds', type=Path, help='file listing one feed URL or local path per line')
    parser.add_argument('--since', default='24h', help='lookback window such as 90m, 24h or 7d')
    parser.add_argument('--db', type=Path, default=Path('rssdigest.sqlite3'), help='sqlite file holding seen items')
    parser.add_argument('--out', type=Path, default=None, help='write the digest here instead of stdout')
    parser.add_argument('--title', default='RSS digest', help='digest heading')
    parser.add_argument('--limit', type=int, default=40, help='maximum items in the digest')
    return parser


def load_source(source: str) -> str:
    if source.startswith(('http://', 'https://')):
        request = urllib_request.Request(source, headers={'User-Agent': USER_AGENT})
        with urllib_request.urlopen(request, timeout=TIMEOUT) as response:
            return response.read().decode('utf-8', 'replace')
    return Path(source).read_text(encoding='utf-8')


def run(args: argparse.Namespace, now: datetime | None = None) -> int:
    moment = now or datetime.now(timezone.utc)
    if args.limit < 1:
        print('rssdigest: --limit must be at least 1', file=sys.stderr)
        return 2
    try:
        window = parse_since(args.since)
    except ValueError as exc:
        print(f'rssdigest: {exc}', file=sys.stderr)
        return 2
    try:
        sources = read_feed_list(args.feeds)
    except OSError as exc:
        print(f'rssdigest: {exc}', file=sys.stderr)
        return 2
    collected = []
    failures = 0
    with SeenStore(args.db) as store:
        for source in sources:
            try:
                items = parse_document(load_source(source), source)
            except (OSError, FeedError, urllib_error.URLError) as exc:
                failures += 1
                print(f'rssdigest: skip {source}: {exc}', file=sys.stderr)
                continue
            fresh = [item for item in within_window(items, window, moment) if store.is_new(item)]
            collected.extend(fresh)
        ordered = sorted(collected, key=lambda item: item.published, reverse=True)[: args.limit]
        digest = render_digest(ordered, args.title, moment, args.limit)
        store.remember(ordered)
    if args.out is None:
        sys.stdout.write(digest)
    else:
        args.out.write_text(digest, encoding='utf-8')
    print(f'rssdigest: {len(ordered)} new item(s), {failures} feed(s) skipped', file=sys.stderr)
    return 0 if failures < max(len(sources), 1) else 1


def main(argv: list[str] | None = None) -> int:
    return run(build_parser().parse_args(argv))


if __name__ == '__main__':
    raise SystemExit(main())
